import os

# List of files to process
non_edible_files = [
    "ner_pipeline_cling_film_bags.py",
    "ner_pipeline_diapers_pads.py",
    "ner_pipeline_baby_shampoo_bath.py",
    "ner_pipeline_boys_toys.py",
    "ner_pipeline_batteries.py",
    "ner_pipeline_electrical_accessories.py",
    "ner_pipeline_home_cleaners.py",
    "ner_pipeline_trendy_toys.py",
    "ner_pipeline_educational_toys.py",
    "ner_pipeline_moisture_deodorant.py",
    "ner_pipeline_electric_fans.py",
    "ner_pipeline_cleaning_tools.py",
    "ner_pipeline_pens.py",
    "ner_pipeline_cleaning_equipment.py",
    "ner_pipeline_baby_skincare.py",
    "ner_pipeline_makeup_tools.py",
    "ner_pipeline_baby_wipes.py"
]

edible_files = [
    "ner_pipeline_stone_fruit.py",
    "ner_pipeline_fresh_vegetables.py",
    "ner_pipeline_packaged_aquatic.py",
    "ner_pipeline_processed_vegetables.py",
    "ner_pipeline_grains.py",
    "ner_pipeline_aquatic_side_dishes.py",
    "ner_pipeline_honey_syrup.py",
    "ner_pipeline_beans.py"
]

base_dir = r"c:\Users\Administrator\Desktop\kemai\ner_pipelines_by_category"

def update_file(filename, is_edible):
    filepath = os.path.join(base_dir, filename)
    if not os.path.exists(filepath):
        print(f"File not found: {filename}")
        return

    with open(filepath, 'r', encoding='utf-8') as f:
        content = f.read()

    # 1. Handle Non-Edible Flavors
    if not is_edible:
        # Replace [口味] section
        # Look for the pattern including the line before/after to be safe, or just regex
        # Pattern for [口味]
        # It usually looks like:
        #    - **[口味]**：**指具体风味描述**。
        #      - 常见：...
        # We want to change it to:
        #    - **[口味]**：此品类通常无口味，请保持为空。
        
        # Simple string replacement might be risky if formatting varies, but let's try strict matching of the template structure
        # Actually, let's use a regex to find the block
        
        # New content for non-edible
        flavor_section_new = "   - **[口味]**：此品类通常无口味，请保持为空。"
        extra_flavor_section_new = "   - **[附加口味]**：此品类通常无口味，请保持为空。"
        
        # We need to find the existing blocks and replace them.
        # Since I can't easily parse the whole structure, I'll assume the standard template structure.
        
        # Strategy: Read line by line and reconstruct
        lines = content.split('\n')
        new_lines = []
        skip_mode = False
        
        i = 0
        while i < len(lines):
            line = lines[i]
            if "**[口味]**：" in line:
                new_lines.append(flavor_section_new)
                # Skip lines until next section
                i += 1
                while i < len(lines) and "**[" not in lines[i] and "字段定义" not in lines[i]:
                     i += 1
                continue
            
            if "**[附加口味]**：" in line:
                new_lines.append(extra_flavor_section_new)
                i += 1
                while i < len(lines) and "**[" not in lines[i] and "字段定义" not in lines[i]:
                     i += 1
                continue
                
            new_lines.append(line)
            i += 1
        
        content = '\n'.join(new_lines)

    # 2. Handle Common Examples Deletion (For Edible ones, or if the above logic didn't trigger/cover everything)
    # The user specifically said: "将上述附加口味中常见：示例全部删掉"
    # For non-edible, we already replaced the whole section with "Empty".
    # For edible, we need to find [附加口味] and remove the "常见：" line inside it.
    
    if is_edible:
        lines = content.split('\n')
        new_lines = []
        in_extra_flavor = False
        
        for line in lines:
            if "**[附加口味]**：" in line:
                in_extra_flavor = True
                new_lines.append(line)
            elif in_extra_flavor and "**[" in line: # Next section started
                in_extra_flavor = False
                new_lines.append(line)
            elif in_extra_flavor and "常见：" in line:
                # Skip this line
                pass
            else:
                new_lines.append(line)
        content = '\n'.join(new_lines)

    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(content)
    print(f"Updated {filename}")

# Process files
for f in non_edible_files:
    update_file(f, is_edible=False)

for f in edible_files:
    update_file(f, is_edible=True)

# Delete _re file
re_file = os.path.join(base_dir, "ner_pipeline_cling_film_bags_re.py")
if os.path.exists(re_file):
    os.remove(re_file)
    print(f"Deleted {re_file}")
