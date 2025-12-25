import csv
import collections
import re

def analyze_ner_completeness(file_path):
    print(f"正在分析文件: {file_path}")
    
    try:
        with open(file_path, 'r', encoding='utf-8-sig') as f:
            reader = csv.DictReader(f)
            rows = list(reader)
    except FileNotFoundError:
        print("错误: 找不到文件 ner_council_results.csv")
        return

    # 定义需要检查的字段列 (排除元数据列)
    SKIP_COLS = {'barcode', 'product_name', 'ai_model', 'rank_score', 'rank_comment', 'agg_rank', 'agg_score', 'conflict_status'}
    FIELD_COLS = [col for col in reader.fieldnames if col not in SKIP_COLS]

    print(f"检查字段: {FIELD_COLS}")
    
    missing_counter = collections.Counter()
    missing_examples = collections.defaultdict(list)
    
    total_checked = 0
    perfect_count = 0
    
    for row in rows:
        # 只检查最终的主席模型结果，或者如果没有主席模型，检查单独的模型结果
        # 这里我们检查所有的行，以便发现个别模型的问题，或者只检查 FINAL_CHAIRMAN
        if row['ai_model'] != 'FINAL_CHAIRMAN':
            continue
            
        total_checked += 1
        product_name = row['product_name']
        if not product_name:
            continue
            
        # 获取所有提取出的值的列表，按长度降序排列，优先去除长词
        extracted_values = []
        for col in FIELD_COLS:
            val = row.get(col, '').strip()
            if val:
                extracted_values.append(val)
        
        # 按长度降序排序，防止短词先被替换导致长词被切断
        # 例如 "四川风味" 和 "四川"，如果先去掉 "四川"，剩 "风味"
        extracted_values.sort(key=len, reverse=True)
        
        leftover = product_name
        for val in extracted_values:
            # 替换一次，防止重复词被多删 (虽然NER通常不重复)
            # 但是要注意：如果商品名是 "金龙鱼金龙鱼调和油" (假设)，而品牌提取了 "金龙鱼"
            # 是应该删一个还是两个？NER原则是原文提取。
            # 简单起见，我们使用 replace(val, "", 1)
            leftover = leftover.replace(val, "", 1)
            
        # 清理剩余字符
        leftover = leftover.strip()
        
        # 忽略一些无意义的字符
        # 比如空格、标点
        leftover = re.sub(r'[ \t\n\r,，.。/、-]', '', leftover)
        
        if not leftover:
            perfect_count += 1
        else:
            # 记录丢失的词
            missing_counter[leftover] += 1
            missing_examples[leftover].append(product_name)

    print(f"\n分析完成:")
    print(f"共检查 FINAL_CHAIRMAN 记录: {total_checked} 条")
    print(f"完全覆盖 (无丢失): {perfect_count} 条")
    print(f"存在丢失: {total_checked - perfect_count} 条")
    
    if missing_counter:
        print("\n=== 丢失词频统计 (Top 20) ===")
        print("注意：这里显示的是去除已识别字段后剩余的字符串片段")
        for term, count in missing_counter.most_common(20):
            print(f"片段: [{term}] - 出现 {count} 次")
            print(f"  示例: {missing_examples[term][:3]}")
            print("-" * 30)
    else:
        print("\n太棒了！没有发现明显的名称丢失情况。")

if __name__ == "__main__":
    analyze_ner_completeness("ner_council_results.csv")
