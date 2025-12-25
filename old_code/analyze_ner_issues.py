import csv
import re

INPUT_FILE = "ner_deepseek_v3_optimized_results.csv"
OUTPUT_REPORT = "ner_issues_report.txt"

def check_issues():
    issues = []
    
    try:
        with open(INPUT_FILE, 'r', encoding='utf-8-sig') as f:
            reader = csv.DictReader(f)
            rows = list(reader)
            
            print(f"正在检查 {len(rows)} 条记录...")
            
            for i, row in enumerate(rows, 1):
                barcode = row.get('barcode', '')
                product_name = row.get('product_name', '')
                brand = row.get('brand_name', '')
                sub_brand = row.get('sub_brand', '')
                category = row.get('category', '')
                attribute = row.get('attribute', '')
                extra_attribute = row.get('extra_attribute', '')
                grade = row.get('grade', '')
                
                # 1. 检查品牌缺失
                if not brand:
                    # 特例：如果没有品牌但有子品牌，可能是提取错位
                    issues.append(f"[行 {i}] [品牌缺失] {product_name} (子品牌: {sub_brand})")
                
                # 2. 检查等级混淆 (等级词出现在属性中)
                grade_keywords = ['一级', '二级', '三级', '特级']
                for kw in grade_keywords:
                    if kw in attribute:
                        issues.append(f"[行 {i}] [等级错位-Attribute] {product_name} -> '{kw}' 应在Grade列 (当前Attribute: {attribute})")
                    if kw in extra_attribute:
                        issues.append(f"[行 {i}] [等级错位-ExtraAttr] {product_name} -> '{kw}' 应在Grade列 (当前ExtraAttr: {extra_attribute})")

                # 3. 检查过长的字段 (可能是提取失败，包含了一长串未分割的文本)
                for field, value in row.items():
                    if field not in ['product_name', 'category_input', 'barcode'] and value and len(value) > 10:
                        # 排除一些合理的组合词
                        if field == 'sub_brand' and len(value) < 15:
                            continue
                        issues.append(f"[行 {i}] [字段过长] {field}: {value} (商品: {product_name})")
                        
                # 4. 检查品类缺失
                if not category:
                    issues.append(f"[行 {i}] [品类缺失] {product_name}")

    except Exception as e:
        print(f"读取文件失败: {e}")
        return

    # 输出报告
    with open(OUTPUT_REPORT, 'w', encoding='utf-8') as f:
        if not issues:
            f.write("未发现明显异常。\n")
            print("未发现明显异常。")
        else:
            f.write(f"共发现 {len(issues)} 个潜在问题:\n\n")
            print(f"共发现 {len(issues)} 个潜在问题。详情请查看 {OUTPUT_REPORT}")
            for issue in issues:
                f.write(issue + "\n")

if __name__ == "__main__":
    check_issues()
