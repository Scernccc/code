import ezdxf
import math
import numpy as np
import os
import argparse

def calculate_angle(p1, p2, p3):
    """
    Calculate the angle at p2 formed by points p1, p2, p3
    Returns angle in degrees
    """
    # Vector from p2 to p1
    v1 = (p1[0] - p2[0], p1[1] - p2[1])
    # Vector from p2 to p3
    v2 = (p3[0] - p2[0], p3[1] - p2[1])
    
    # Calculate dot product and magnitudes
    dot_product = v1[0] * v2[0] + v1[1] * v2[1]
    mag_v1 = math.sqrt(v1[0]**2 + v1[1]**2)
    mag_v2 = math.sqrt(v2[0]**2 + v2[1]**2)
    
    # Avoid division by zero
    if mag_v1 == 0 or mag_v2 == 0:
        return 180.0
    
    # Calculate angle in radians then convert to degrees
    cos_angle = dot_product / (mag_v1 * mag_v2)
    # Clamp value to avoid numerical errors
    cos_angle = max(-1, min(1, cos_angle))
    
    angle_rad = math.acos(cos_angle)
    angle_deg = math.degrees(angle_rad)
    
    return angle_deg

def is_closed_entity(entity):
    """
    Check if an entity is closed (for polyline entities)
    """
    if entity.dxftype() == 'LWPOLYLINE':
        return entity.closed
    elif entity.dxftype() == 'POLYLINE':
        return entity.is_closed
    elif entity.dxftype() == 'POLYLINE2D':
        return entity.closed
    return False

def get_entity_points(entity):
    """
    Extract points from different types of entities
    """
    points = []
    
    if entity.dxftype() == 'LWPOLYLINE':
        # For LWPOLYLINE, vertices is a list of points
        points = list(entity.vertices())
    elif entity.dxftype() == 'POLYLINE':
        # For POLYLINE, we need to get vertices from the entity
        points = [(v.dxf.location.x, v.dxf.location.y) for v in entity.vertices]
    elif entity.dxftype() == 'POLYLINE2D':
        # For POLYLINE2D, vertices is a method that returns points
        points = list(entity.vertices())
        
    return points

def remove_invalid_corners(input_dxf_dir, output_dxf_dir, tolerance=2.0):
    """
    Open DXF file, iterate through each entity, check if on room/door/window layers,
    verify if closed, and remove points with near-straight angles.
    Args:
        input_dxf_path (str): Path to input DXF file
        output_dxf_path (str): Path to save modified DXF file
        tolerance (float): Angle tolerance in degrees (default 5°)
                          Points with angles in range (0±tolerance) or (180±tolerance) will be removed
    """
    not_closed_entity_scene_list = []
    no_floorplan_dxf_scene_list = []
    
    processed_count = 0
    
    # Iterate through items in the input directory
    for item in os.listdir(input_dxf_dir):
        item_path = os.path.join(input_dxf_dir, item)
        if not os.path.isdir(item_path):
            continue
        
        print(f"Processing 子目录: {item}")

        # --- 修改部分开始: 支持 floorplan_rot.dxf 和 floorplan.dxf ---
        potential_filenames = ['floorplan_rot.dxf', 'floorplan.dxf']
        input_dxf_path = None
        
        for fname in potential_filenames:
            temp_path = os.path.join(input_dxf_dir, item, 'Annotations', fname)
            if os.path.exists(temp_path):
                input_dxf_path = temp_path
                print(f"  Found file: {fname}")
                break
        
        if input_dxf_path is None:
            no_floorplan_dxf_scene_list.append(item)
            print(f"  Warning: No floorplan.dxf or floorplan_rot.dxf found in {item}/Annotations/. Skipping...")
            continue
        # --- 修改部分结束 ---

        # Read the DXF file
        try:
            doc = ezdxf.readfile(input_dxf_path)
        except Exception as e:
            print(f"  Error reading file {input_dxf_path}: {e}")
            continue

        msp = doc.modelspace()
        
        # Define target layers (case insensitive)
        target_layers = {'room', 'door', 'window','master_bedroom', 'guest_bedroom', 'living_room', \
                        'storage_room', 'kitchen', 'bathroom', 'balcony', 'ordinary_window', 'bay_window', \
                        'sliding_door', 'front_door', 'ordinary_door'}
        
        processed_entities = 0
        modified_entities = 0
        
        # Iterate through all entities in modelspace
        for entity in msp:
            # Get the layer name and convert to lowercase for comparison
            layer_name = entity.dxf.layer.lower() if hasattr(entity.dxf, 'layer') else ""
            
            # Check if entity is on one of the target layers
            if layer_name in target_layers:
                # Only process polyline entities
                # print(f"{entity.dxftype()}")
                if entity.dxftype() in ['LWPOLYLINE', 'POLYLINE', 'POLYLINE2D']:
                    processed_entities += 1
                    
                    # Get vertices based on entity type
                    points = get_entity_points(entity)
                    # print(np.array(points))

                    # Check if the entity is closed by comparing first and last points
                    is_closed = False
                    if len(points) > 2:
                        first_point = np.array(points[0])
                        last_point = np.array(points[-1])
                        distance = math.sqrt((first_point[0] - last_point[0])**2 + 
                                        (first_point[1] - last_point[1])**2)
                        # If distance is less than a small threshold, consider it closed
                        is_closed = distance < 1e-6  # Adjust threshold as needed
                    
                    # Check if entity is closed
                    if not is_closed:
                        not_closed_entity_scene_list.append(item + ' ' + layer_name + ' ' + str(first_point) + ' ' + str(last_point))
                        print(f"Warning: Entity on layer {input_dxf_path} '{layer_name}' first point: {str(first_point)}, close point: {str(last_point)} is not closed. Skipping...")
                        continue
                    # else:
                        # print(f"Entity on layer '{layer_name}' is closed.")

                    # Need at least 3 points to process
                    if len(points) < 3:
                        continue
                    
                    # For closed polygons, we can remove points
                    # We'll mark points for removal
                    points_to_remove = []
                    
                    # Process each point
                    valid_points = points[:-1] # Exclude duplicate last point for calculation
                    num_points = len(valid_points)
                    
                    for i in range(num_points):
                        # Skip if already marked for removal
                        if i in points_to_remove:
                            continue
                        
                        # Get current point and neighbors
                        curr_point = valid_points[i]
                        
                        # Handle closed polygon indexing
                        prev_index = (i - 1) % num_points
                        next_index = (i + 1) % num_points
                        
                        prev_point = valid_points[prev_index]
                        next_point = valid_points[next_index]
                        
                        # Calculate angle at current point
                        angle = calculate_angle(prev_point, curr_point, next_point)
                        
                        # Check if angle is close to 0° or 180°
                        if (abs(angle) <= tolerance) or (abs(angle - 180) <= tolerance):
                            points_to_remove.append(i)
                    
                    # If we have points to remove
                    if points_to_remove:
                        # Create new points list without removed points
                        new_points = []
                        for i, point in enumerate(points):
                            # Note: careful with indices because points list includes the closed point at end
                            # valid_points indices map 1:1 to points indices up to -1
                            if i < num_points: 
                                if i not in points_to_remove:
                                    new_points.append(point)
                            else:
                                # This is the closing point (last point)
                                # We need to ensure the polygon remains closed
                                pass
                        
                        # Re-close the polygon explicitly
                        if new_points:
                            new_points.append(new_points[0])

                        # Update entity with new points if we still have enough points
                        if len(new_points) >= 3:
                            try:
                                if entity.dxftype() == 'LWPOLYLINE':
                                    entity.set_points(new_points)
                                elif entity.dxftype() == 'POLYLINE2D':
                                    entity.set_points(new_points)
                                
                                modified_entities += 1
                                print(f"Modified entity on layer '{layer_name}': Removed {len(points_to_remove)} points")
                            except Exception as e:
                                print(f"Warning: Could not update entity on layer '{layer_name}': {e}")
                        elif len(new_points) < 3:
                            print(f"Warning: Entity on layer '{layer_name}' would have fewer than 3 points after cleanup. Skipping modification.")

        
        # Save the modified DXF file
        scene_dir = os.path.join(output_dxf_dir, item)
        if not os.path.exists(scene_dir):
            os.makedirs(scene_dir)
        Annotations_dir = os.path.join(scene_dir, 'Annotations')
        if not os.path.exists(Annotations_dir):
            os.makedirs(Annotations_dir)  
        
        output_dxf_path = os.path.join(Annotations_dir, 'floorplan.dxf') 
        
        # Uncommented the save command so the script actually works
        doc.saveas(output_dxf_path)
        
        print(f"  - Processed entities: {processed_entities}  - Modified entities: {modified_entities}")
        print(f"  - Output saved to: {output_dxf_path}")
        processed_count += 1
    
    print(f"Processed {processed_count} scenes, there were {len(not_closed_entity_scene_list)} scenes with un-closed entities")
    not_closed_entity_scene_file = os.path.join(output_dxf_dir, 'not_closed_entity_scene.csv')
    with open(not_closed_entity_scene_file, 'w', encoding='utf-8') as f:
        for item in not_closed_entity_scene_list:
            f.write(str(item) + '\n')
    print(f"Appended {len(not_closed_entity_scene_list)} items to {not_closed_entity_scene_file}")

    no_floorplan_dxf_scene_file = os.path.join(output_dxf_dir, 'no_floorplan_dxf_scene.csv')
    with open(no_floorplan_dxf_scene_file, 'w', encoding='utf-8') as f:
        for item in no_floorplan_dxf_scene_list:
            f.write(str(item) + '\n')
    print(f"Appended {len(no_floorplan_dxf_scene_list)} items to {no_floorplan_dxf_scene_file}")

# Example usage
if __name__ == "__main__":

    parser = argparse.ArgumentParser(description="Remove invalid corners from DXF files")
    parser.add_argument("-i", "--input", required=True, help="Input directory containing DXF files")
    parser.add_argument("-o", "--output", required=True, help="Output directory for processed DXF files")
    parser.add_argument("-t", "--tolerance", type=float, default=2.0, 
                        help="Angle tolerance in degrees (default: 2.0)")
    
    args = parser.parse_args()
    
    input_dir = args.input
    output_dir = args.output
    
    # Process the DXF file
    if not os.path.exists(output_dir):
        os.makedirs(output_dir, exist_ok=True)
    
    remove_invalid_corners(input_dir, output_dir, tolerance=args.tolerance)