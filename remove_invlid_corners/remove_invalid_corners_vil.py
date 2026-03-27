import ezdxf
import math
import numpy as np
import os
import argparse
import sys

# --- 全局配置 ---
# 在这里修改最大楼层数 (例如改为 20，脚本就会扫描 L1_rot 到 L20_rot)
MAX_LEVEL = 15  

def calculate_angle(p1, p2, p3):
    """
    计算 p1-p2-p3 在 p2 处形成的夹角 (返回度数)
    """
    v1 = (p1[0] - p2[0], p1[1] - p2[1])
    v2 = (p3[0] - p2[0], p3[1] - p2[1])
    
    dot_product = v1[0] * v2[0] + v1[1] * v2[1]
    mag_v1 = math.sqrt(v1[0]**2 + v1[1]**2)
    mag_v2 = math.sqrt(v2[0]**2 + v2[1]**2)
    
    if mag_v1 == 0 or mag_v2 == 0:
        return 180.0
    
    # 限制在 [-1, 1] 范围内避免浮点误差导致的报错
    cos_angle = dot_product / (mag_v1 * mag_v2)
    cos_angle = max(-1, min(1, cos_angle))
    
    angle_rad = math.acos(cos_angle)
    angle_deg = math.degrees(angle_rad)
    
    return angle_deg

def get_entity_points(entity):
    """
    从不同类型的实体中提取顶点坐标
    """
    points = []
    if entity.dxftype() == 'LWPOLYLINE':
        points = list(entity.vertices())
    elif entity.dxftype() == 'POLYLINE':
        points = [(v.dxf.location.x, v.dxf.location.y) for v in entity.vertices]
    elif entity.dxftype() == 'POLYLINE2D':
        points = list(entity.vertices())
    return points

def remove_invalid_corners(input_dxf_dir, output_dxf_dir, tolerance=2.0):
    not_closed_entity_scene_list = []
    no_floorplan_dxf_scene_list = []
    
    # --- 1. 定义目标文件名 ---
    # 根据需求：floorplan_B_rot.dxf 和 floorplan_Li_rot.dxf
    target_filenames = ['floorplan_B_rot.dxf'] + \
                       [f'floorplan_L{i}_rot.dxf' for i in range(1, MAX_LEVEL + 1)]

    # --- 2. 定义目标图层 ---
    target_layers = {
        'room', 'door', 'window', 
        'master_bedroom', 'guest_bedroom', 'living_room',
        'storage_room', 'kitchen', 'bathroom', 
        'balcony', 'ordinary_window', 'bay_window',
        'sliding_door', 'front_door', 'ordinary_door',
        'single_flight_stair', 'double_flight_stair', 'light_well',
        'underground_garage', 'rolling_shutter_door', 
        'void_room', 'column', 'opening', 'closed_door'
    }

    print(f"Scanning directory: {input_dxf_dir}")
    print(f"Target files (B + L1~L{MAX_LEVEL}): floorplan_B_rot.dxf, floorplan_L*_rot.dxf")

    # --- 3. 智能场景识别 ---
    scenes_to_process = []
    
    # 检查 A: 根目录下是否有目标文件 (单场景模式)
    root_files_exist = False
    try:
        actual_files = os.listdir(input_dxf_dir)
        actual_files_lower = {f.lower(): f for f in actual_files}
        
        for target in target_filenames:
            if target.lower() in actual_files_lower:
                root_files_exist = True
                break
    except Exception as e:
        print(f"Error accessing input directory: {e}")
        return

    if root_files_exist:
        print(f"\n[Mode] Detected DXF files directly in root.")
        scenes_to_process.append({
            'source_dir': input_dxf_dir,
            'output_dir': output_dxf_dir, 
            'name': 'Root'
        })
    else:
        # 检查 B: 遍历子目录 (批量模式)
        print(f"\n[Mode] Scanning subdirectories...")
        subdirs = [d for d in os.listdir(input_dxf_dir) if os.path.isdir(os.path.join(input_dxf_dir, d))]
        
        for item in subdirs:
            item_path = os.path.join(input_dxf_dir, item)
            
            # 策略 1: 检查 item/Annotations/xxx.dxf
            anno_path = os.path.join(item_path, 'Annotations')
            if os.path.exists(anno_path):
                if any(os.path.exists(os.path.join(anno_path, f)) for f in target_filenames):
                    scenes_to_process.append({
                        'source_dir': anno_path,
                        'output_dir': os.path.join(output_dxf_dir, item, 'Annotations'),
                        'name': item
                    })
                    continue 
            
            # 策略 2: 检查 item/xxx.dxf
            if any(os.path.exists(os.path.join(item_path, f)) for f in target_filenames):
                scenes_to_process.append({
                    'source_dir': item_path,
                    'output_dir': os.path.join(output_dxf_dir, item),
                    'name': item
                })
                continue
            
            no_floorplan_dxf_scene_list.append(item)

    print(f"Found {len(scenes_to_process)} location(s) to process.\n")
    
    if len(scenes_to_process) == 0:
        print("ERROR: No valid DXF files found. Please check your input path and file names.")
        return

    # --- 4. 开始处理 ---
    processed_count = 0
    
    for scene in scenes_to_process:
        source_dir = scene['source_dir']
        out_dir = scene['output_dir']
        scene_name = scene['name']
        
        if not os.path.exists(out_dir):
            os.makedirs(out_dir, exist_ok=True)

        # 遍历所有可能的文件名
        for fname in target_filenames:
            dxf_path = os.path.join(source_dir, fname)
            
            if not os.path.exists(dxf_path):
                continue
                
            print(f"  > Processing file: {fname}")
            
            try:
                doc = ezdxf.readfile(dxf_path)
            except Exception as e:
                print(f"    Error reading {fname}: {e}")
                continue

            msp = doc.modelspace()
            modified_entities = 0
            
            for entity in msp:
                layer_name = entity.dxf.layer.lower() if hasattr(entity.dxf, 'layer') else ""
                
                if layer_name in target_layers:
                    if entity.dxftype() in ['LWPOLYLINE', 'POLYLINE', 'POLYLINE2D']:
                        points = get_entity_points(entity)

                        # 检查闭合性
                        is_closed = False
                        if len(points) > 2:
                            first_point = np.array(points[0])
                            last_point = np.array(points[-1])
                            distance = math.sqrt((first_point[0] - last_point[0])**2 + 
                                            (first_point[1] - last_point[1])**2)
                            is_closed = distance < 1e-6 
                        
                        if not is_closed:
                            record_name = f"{scene_name}/{fname}"
                            not_closed_entity_scene_list.append(record_name + ' ' + layer_name + ' ' + str(first_point) + ' ' + str(last_point))
                            print(f"    [Warning] Unclosed entity in {fname} layer '{layer_name}'")
                            continue

                        if len(points) < 3:
                            continue
                        
                        # 移除无效拐角
                        points_to_remove = []
                        valid_points = points[:-1] # 排除重复的闭合点进行计算
                        num_points = len(valid_points)
                        
                        for i in range(num_points):
                            if i in points_to_remove: continue
                            
                            curr_point = valid_points[i]
                            prev_index = (i - 1) % num_points
                            next_index = (i + 1) % num_points
                            prev_point = valid_points[prev_index]
                            next_point = valid_points[next_index]
                            
                            angle = calculate_angle(prev_point, curr_point, next_point)
                            
                            # 检查角度是否接近 0 或 180
                            if (abs(angle) <= tolerance) or (abs(angle - 180) <= tolerance):
                                points_to_remove.append(i)
                        
                        if points_to_remove:
                            new_points = []
                            for i, point in enumerate(points):
                                # 注意：valid_points 的索引与 points 前 num_points 个对应
                                if i < num_points: 
                                    if i not in points_to_remove:
                                        new_points.append(point)
                            
                            # 重新闭合多段线
                            if new_points:
                                new_points.append(new_points[0]) 

                            if len(new_points) >= 3:
                                try:
                                    if entity.dxftype() == 'LWPOLYLINE':
                                        entity.set_points(new_points)
                                    elif entity.dxftype() == 'POLYLINE2D':
                                        entity.set_points(new_points)
                                    modified_entities += 1
                                except Exception as e:
                                    print(f"    Error updating entity: {e}")

            # 保存文件
            output_dxf_path = os.path.join(out_dir, fname)
            doc.saveas(output_dxf_path)
            print(f"    Saved: {output_dxf_path} (Modified: {modified_entities})")

        processed_count += 1

    # --- 5. 生成报告 ---
    print(f"\nProcessing complete. Scanned {processed_count} locations.")
    
    not_closed_file = os.path.join(output_dxf_dir, 'not_closed_entity_scene.csv')
    with open(not_closed_file, 'w', encoding='utf-8') as f:
        for item in not_closed_entity_scene_list:
            f.write(str(item) + '\n')
    print(f"Report 1: {not_closed_file}")

    missing_file = os.path.join(output_dxf_dir, 'no_floorplan_dxf_scene.csv')
    with open(missing_file, 'w', encoding='utf-8') as f:
        for item in no_floorplan_dxf_scene_list:
            f.write(str(item) + '\n')
    print(f"Report 2: {missing_file}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Remove invalid corners from DXF files")
    parser.add_argument("-i", "--input", required=True, help="Input directory")
    parser.add_argument("-o", "--output", required=True, help="Output directory")
    parser.add_argument("-t", "--tolerance", type=float, default=2.0, help="Angle tolerance")
    
    args = parser.parse_args()
    
    if not os.path.exists(args.output):
        os.makedirs(args.output, exist_ok=True)
    
    remove_invalid_corners(args.input, args.output, tolerance=args.tolerance)