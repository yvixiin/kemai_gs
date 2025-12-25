import os
import re
import glob

# Directory containing the pipeline scripts and results
base_dir = r"c:\Users\Administrator\Desktop\kemai\ner_pipelines_by_category"

def get_category_name_from_script(script_path):
    try:
        with open(script_path, 'r', encoding='utf-8') as f:
            content = f.read()
            # Look for category name in PROMPT_TEMPLATE
            # Pattern: 【(.*?)】
            match = re.search(r"【(.*?)】", content)
            if match:
                return match.group(1)
            
            # Fallback: Look for category_name variable in create_* scripts config structure
            # But we are reading the generated pipeline script, so it should be in the prompt.
            
    except Exception as e:
        print(f"Error reading {script_path}: {e}")
    return None

def main():
    print("Starting renaming process...")
    
    # Find all pipeline scripts
    pipeline_scripts = glob.glob(os.path.join(base_dir, "ner_pipeline_*.py"))
    
    mapping = {}
    
    for script_path in pipeline_scripts:
        filename = os.path.basename(script_path)
        # Extract suffix: ner_pipeline_{suffix}.py
        if filename.startswith("ner_pipeline_") and filename.endswith(".py"):
            suffix = filename[13:-3] # remove ner_pipeline_ and .py
            
            # Skip if suffix contains Chinese (already processed or manual)
            # But wait, we want to map English suffix to Chinese category.
            
            category_name = get_category_name_from_script(script_path)
            if category_name:
                # Clean category name (sometimes it might have extra chars)
                category_name = category_name.strip()
                mapping[suffix] = category_name
                # print(f"Mapped {suffix} -> {category_name}")

    # Manually defined mappings for failed cases
    manual_mappings = {
        "concentrated_juice": "浓缩果蔬汁饮料",
        "dairy_drinks": "含乳_蛋白_谷物饮料",
        "frozen_dairy": "冷冻奶油_奶酪",
        "frozen_ingredients": "冷冻半成品配料_馅料",
        "frozen_vegetables": "冷冻包装蔬菜",
        "insecticide": "杀虫_驱蚊用品",
        "instant_noodles": "方便米线_面制品",
        "noodles": "包装煮食米面_粉_制品",
        "oil_wine": "调味油汁_料酒",
        "pastry": "糕点_烘焙食品",
        "seasoning_powder": "调味粉_干调味料",
        "shampoo": "洗发_护发品",
        "toilet_paper": "卫生纸_生活用纸",
        "vegetarian_snack": "休闲素食_豆干_辣条",
        "water": "瓶装水_饮用水",
        "edible_powder": "食用粉",
        "ice_cream_category_final": "冰淇淋",
        "popsicles": "冰棒_棒冰"
    }
    mapping.update(manual_mappings)

    print(f"Found {len(mapping)} mappings.")

    # Find all result CSVs
    result_files = glob.glob(os.path.join(base_dir, "ner_results_*.csv"))
    
    renamed_count = 0
    for result_path in result_files:
        filename = os.path.basename(result_path)
        # Check if it's an English name that needs renaming
        # filename is ner_results_{suffix}.csv
        
        if filename.startswith("ner_results_") and filename.endswith(".csv"):
            current_suffix = filename[12:-4] # remove ner_results_ and .csv
            
            # Skip if already Chinese (simple check: if it's in mapping values but not keys? No, keys are English)
            # If current_suffix is in mapping keys, it's English and we have a target.
            
            if current_suffix in mapping:
                target_name = mapping[current_suffix]
                
                # Check if target name is different (to avoid renaming Chinese to Chinese if logic is flawed)
                if current_suffix != target_name:
                    # Normalize target name: replace / with _
                    target_name = target_name.replace('/', '_').replace('\\', '_')
                    
                    new_filename = f"ner_results_{target_name}.csv"
                    new_path = os.path.join(base_dir, new_filename)
                    
                    try:
                        # Use os.replace to overwrite if exists
                        os.replace(result_path, new_path)
                        print(f"Renamed: {filename} -> {new_filename}")
                        renamed_count += 1
                        
                        # Also try to rename cache file if exists
                        cache_filename = f"ner_cache_{current_suffix}.json"
                        cache_path = os.path.join(base_dir, cache_filename)
                        if os.path.exists(cache_path):
                            new_cache_filename = f"ner_cache_{target_name}.json"
                            new_cache_path = os.path.join(base_dir, new_cache_filename)
                            # Overwrite cache too
                            os.replace(cache_path, new_cache_path)
                            print(f"  Renamed cache: {cache_filename} -> {new_cache_filename}")
                                    
                    except Exception as e:
                        print(f"Error renaming {filename}: {e}")
            else:
                # If suffix not in mapping, maybe it's already Chinese or we missed the mapping
                pass

    print(f"Renaming complete. Renamed {renamed_count} files.")

if __name__ == "__main__":
    main()
