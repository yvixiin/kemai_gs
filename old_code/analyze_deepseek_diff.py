import csv
import os

def analyze_diff(input_file, output_file):
    print(f"正在分析文件: {input_file}")
    
    if not os.path.exists(input_file):
        print(f"错误: 找不到文件 {input_file}")
        return

    # 读取CSV
    with open(input_file, 'r', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        rows = list(reader)
        fieldnames = reader.fieldnames

    # 字段列表 (排除元数据)
    SKIP_COLS = {'barcode', 'product_name', 'ai_model', 'rank_score', 'rank_comment', 'agg_rank', 'agg_score', 'conflict_status'}
    COMPARE_COLS = [col for col in fieldnames if col not in SKIP_COLS]
    
    # 组织数据: barcode -> { model_name: row }
    data_by_barcode = {}
    
    deepseek_model_name = "Pro/deepseek-ai/DeepSeek-V3"
    final_model_name = "FINAL_CHAIRMAN"
    
    for row in rows:
        barcode = row['barcode']
        model = row['ai_model']
        
        if barcode not in data_by_barcode:
            data_by_barcode[barcode] = {}
        
        data_by_barcode[barcode][model] = row

    # 找出差异
    output_rows = []
    
    # 统计
    total_products = len(data_by_barcode)
    diff_count = 0
    
    # 确定输出字段：保留原始所有字段，并在最前面添加 diff_details
    # 我们使用 reader.fieldnames 作为基础
    output_fieldnames = ['diff_details'] + fieldnames
    
    for barcode, models_data in data_by_barcode.items():
        if deepseek_model_name in models_data and final_model_name in models_data:
            deepseek_row = models_data[deepseek_model_name]
            final_row = models_data[final_model_name]
            
            diff_fields = []
            for col in COMPARE_COLS:
                v1 = deepseek_row.get(col, '').strip()
                v2 = final_row.get(col, '').strip()
                
                if v1 != v2:
                    diff_fields.append(col)
            
            if diff_fields:
                diff_count += 1
                diff_desc = "; ".join(diff_fields)
                
                # 准备输出行，添加差异描述
                row1 = deepseek_row.copy()
                row1['diff_details'] = diff_desc
                output_rows.append(row1)
                
                row2 = final_row.copy()
                row2['diff_details'] = diff_desc
                output_rows.append(row2)
                
                # 可选：添加一个空行作为分隔（但在CSV中空行可能不太好处理，这里就不加了，依靠排序）
                
    # 写入结果
    with open(output_file, 'w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=output_fieldnames)
        writer.writeheader()
        writer.writerows(output_rows)
        
    print(f"分析完成。")
    print(f"共处理商品: {total_products}")
    print(f"发现差异商品: {diff_count}")
    print(f"差异详情已写入: {output_file}")

if __name__ == "__main__":
    analyze_diff("ner_council_results.csv", "deepseek_vs_final_full_diff.csv")
