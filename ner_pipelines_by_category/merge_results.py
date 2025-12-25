import os
import glob
import csv

def merge_csv_files(input_dir, output_file):
    all_files = glob.glob(os.path.join(input_dir, "ner_results_*.csv"))
    print(f"Found {len(all_files)} files to merge.")

    if not all_files:
        print("No files found.")
        return

    # 严格指定的字段顺序 (不包含 source_file)
    target_fields = [
        "barcode", "product_name", "enterprise", "brand", "sub_brand",
        "category",
        "flavor_1", "flavor_2", "flavor_3",
        "process",
        "attribute_1", "attribute_2", "attribute_3",
        "function_1", "function_2", "function_3",
        "pack_type", "pack_material", "pack_quantity", "pack_unit",
        "spec", "capacity", "size", "color", "material", "origin",
        "grade", "scene", "model"
    ]

    print(f"Target columns: {target_fields}")

    total_rows = 0
    with open(output_file, 'w', encoding='utf-8-sig', newline='') as fout:
        writer = csv.DictWriter(fout, fieldnames=target_fields, extrasaction='ignore')
        writer.writeheader()

        for filename in all_files:
            try:
                with open(filename, 'r', encoding='utf-8-sig') as fin:
                    reader = csv.DictReader(fin)
                    file_rows = 0
                    for row in reader:
                        # 仅保留目标字段，忽略其他多余字段（如 scent, category_input 等）
                        # DictWriter 的 extrasaction='ignore' 会自动处理多余字段
                        # 但如果缺少字段，我们需要补全为空值
                        clean_row = {k: row.get(k, '') for k in target_fields}
                        writer.writerow(clean_row)
                        file_rows += 1
                    print(f"Loaded {os.path.basename(filename)}: {file_rows} rows")
                    total_rows += file_rows
            except Exception as e:
                print(f"Error merging data from {filename}: {e}")

    print(f"\nSuccessfully merged {total_rows} rows into {output_file}")

if __name__ == "__main__":
    input_directory = r"c:\Users\Administrator\Desktop\kemai\ner_pipelines_by_category"
    output_filename = r"c:\Users\Administrator\Desktop\kemai\data\ner_results_all_merged.csv"
    merge_csv_files(input_directory, output_filename)
