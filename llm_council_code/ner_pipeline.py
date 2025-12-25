#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
食用油商品名称NER识别和专家投票测试
"""

import json
import csv
import time
import os
from typing import Dict, List, Optional
import requests

# 模型配置
MODELS = [
    "inclusionAI/Ling-flash-2.0",  # 主席模型
    "Qwen/Qwen3-8B",
    "THUDM/glm-4-9b-chat"
]

# API配置
API_KEY = "sk-agxadtgwxnvbdvzfwvgtxfzwvckbyfydjqpmjpveykioumba"
API_BASE = "https://api.siliconflow.cn/v1"
CHAT_ENDPOINT = f"{API_BASE}/chat/completions"

# NER字段映射
FIELD_MAPPING = {
    "品牌": "brand_name",
    "子品牌/系列": "sub_brand",
    "品类": "category", 
    "口味": "flavor",
    "附加口味": "extra_flavor",
    "加工工艺": "process",
    "功能特性": "attribute",
    "附加功能特性": "extra_attribute",
    "包装": "package",
    "规格": "spec",
    "容量": "capacity",
    "产地": "origin",
    "等级": "grade",
    "场景": "scene",
    "数量": "quantity",
    "单位": "unit",
    "型号": "model_name"
}

CHINESE_KEYS = list(FIELD_MAPPING.values())

def _post_chat(model: str, messages: List[Dict], params: Optional[Dict] = None) -> str:
    """调用硅基流动API"""
    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json"
    }
    
    payload = {
        "model": model,
        "messages": messages,
        "temperature": 0.2,
        "stream": False
    }
    
    if params:
        payload.update(params)
    
    try:
        response = requests.post(CHAT_ENDPOINT, headers=headers, json=payload, timeout=60)
        response.raise_for_status()
        result = response.json()
        return result["choices"][0]["message"]["content"]
    except Exception as e:
        print(f"API调用失败 {model}: {str(e)}")
        raise

def _extract_json(text: str) -> Dict:
    """从文本中提取JSON"""
    try:
        # 尝试直接解析
        return json.loads(text.strip())
    except:
        # 尝试从文本中提取JSON部分
        import re
        json_pattern = r'\{[^{}]*"品牌"[^{}]*\}'
        match = re.search(json_pattern, text)
        if match:
            try:
                return json.loads(match.group())
            except:
                pass
        
        # 如果都失败了，返回空结构
        return {k: "" for k in FIELD_MAPPING.keys()}

def _ner_messages(product_name: str, category: str = "食用油") -> List[Dict]:
    """生成NER识别的提示词"""
    prompt = f"""对「{product_name}」（类别: {category}）进行NER，返回JSON：
{{"品牌":"","子品牌/系列":"","品类":"","口味":"","附加口味":"","加工工艺":"","功能特性":"","附加功能特性":"","包装":"","规格":"","容量":"","产地":"","等级":"","场景":"","数量":"","单位":"","型号":""}}

示例（仅供参考）：
1. 「力和香一级花生油5L/桶」
{{"品牌": "力和香","子品牌/系列": "", "品类": "花生油", "口味": "", "附加口味": "", "加工工艺": "", "功能特性": "", "附加功能特性": "", "包装": "桶", "规格": "5L", "容量": "", "产地": "", "等级": "一级", "场景": "", "数量": "", "单位": "", "型号": ""}}

2. 「鲁花5S一级花生油5L」
{{"品牌": "鲁花","子品牌/系列": "5S", "品类": "花生油", "口味": "", "附加口味": "", "加工工艺": "", "功能特性": "", "附加功能特性": "", "包装": "", "规格": "5L", "容量": "", "产地": "", "等级": "一级", "场景": "", "数量": "", "单位": "", "型号": ""}}

3. 「金龙鱼非转基因压榨一级大豆油1.8L」
{{"品牌": "金龙鱼","子品牌/系列": "", "品类": "大豆油", "口味": "", "附加口味": "", "加工工艺": "压榨", "功能特性": "非转基因", "附加功能特性": "", "包装": "", "规格": "1.8L", "容量": "", "产地": "", "等级": "一级", "场景": "", "数量": "", "单位": "", "型号": ""}}

4. 「福临门非转基因压榨玉米油5L」
{{"品牌": "福临门","子品牌/系列": "", "品类": "玉米油", "口味": "", "附加口味": "", "加工工艺": "压榨", "功能特性": "非转基因", "附加功能特性": "", "包装": "", "规格": "5L", "容量": "", "产地": "", "等级": "", "场景": "", "数量": "", "单位": "", "型号": ""}}

5. 「多力低芥酸浓香菜籽油5L」
{{"品牌": "多力","子品牌/系列": "", "品类": "菜籽油", "口味": "浓香", "附加口味": "", "加工工艺": "", "功能特性": "低芥酸", "附加功能特性": "", "包装": "", "规格": "5L", "容量": "", "产地": "", "等级": "", "场景": "", "数量": "", "单位": "", "型号": ""}}

要求：
- 一词一用：同一词只能归属一个实体
- 保持完整语义，避免拆分
- 仅返回JSON，不含其他文本

现在请对「{product_name}」进行NER识别："""

    return [{"role": "user", "content": prompt}]

def _ranking_messages(product_name: str, model_results: Dict[str, Dict]) -> List[Dict]:
    """生成模型间审阅排名的提示词"""
    results_text = ""
    for model, result in model_results.items():
        results_text += f"\n{model}的结果：\n{json.dumps(result, ensure_ascii=False)}\n"
    
    prompt = f"""作为评审专家，请对以下食用油商品名称「{product_name}」的NER识别结果进行审阅和排名。

{results_text}

请按照实体识别的准确性进行排名，考虑因素包括：
1. 实体识别的准确性（特别是品牌、品类、规格等关键字段）
2. 字段填充的完整性
3. 是否符合"一词一用"原则
4. 是否保持完整语义

请返回一个JSON格式的排名结果，包含对每个模型结果的评分（1-5分）和简短评语：
{{"inclusionAI/Ling-flash-2.0": {{"score": 4, "comment": "识别准确，..."}}, "Qwen/Qwen3-8B": {{"score": 3, "comment": "..."}}, "THUDM/glm-4-9b-chat": {{"score": 5, "comment": "..."}}}}"""

    return [{"role": "user", "content": prompt}]

def _chairman_messages(product_name: str, model_results: Dict[str, Dict], rankings: Dict[str, Dict]) -> List[Dict]:
    """生成主席模型最终整合的提示词"""
    results_text = ""
    for model, result in model_results.items():
        results_text += f"\n{model}的NER结果：\n{json.dumps(result, ensure_ascii=False)}\n"
    
    rankings_text = "\n各模型的排名评分：\n"
    for model, ranking in rankings.items():
        rankings_text += f"{model}: 评分{ranking['score']}, 评语: {ranking['comment']}\n"
    
    prompt = f"""作为"大模型主席"，请综合所有信息，为食用油商品名称「{product_name}」生成最终的NER识别结果。

{results_text}
{rankings_text}

请基于以下原则生成最终结果：
1. 优先考虑评分最高的模型的识别结果
2. 结合所有模型的优点，修正可能的错误
3. 确保符合"一词一用"原则
4. 保持完整语义，避免拆分
5. 确保JSON格式正确完整

请仅返回最终的JSON结果，不要包含其他解释文字："""

    return [{"role": "user", "content": prompt}]

def _rate_limit_sleep(index: int, delay: float = 1.0):
    """速率限制，避免API调用过于频繁"""
    if index > 0:
        time.sleep(delay)

def run_for_product(product_name: str, category_cn: str = "食用油") -> Dict:
    """对单个商品进行完整的NER识别流程"""
    print(f"正在处理: {product_name}")
    
    # 第一步：各模型进行NER识别
    model_results = {}
    for i, model in enumerate(MODELS):
        try:
            messages = _ner_messages(product_name, category_cn)
            content = _post_chat(model, messages, params={"temperature": 0.2, "stream": False})
            ner_result = _extract_json(content)
            model_results[model] = ner_result
            print(f"  {model}: 完成NER识别")
        except Exception as e:
            print(f"  {model}: NER识别失败 - {str(e)}")
            model_results[model] = {k: "" for k in FIELD_MAPPING.keys()}
        
        _rate_limit_sleep(i)
    
    # 第二步：模型间相互审阅排名
    rankings = {}
    for i, model in enumerate(MODELS):
        try:
            messages = _ranking_messages(product_name, model_results)
            content = _post_chat(model, messages, params={"temperature": 0.3, "stream": False})
            ranking_result = _extract_json(content)
            
            # 确保排名格式正确
            if isinstance(ranking_result, dict):
                for m in MODELS:
                    if m in ranking_result and isinstance(ranking_result[m], dict):
                        if m not in rankings:
                            rankings[m] = ranking_result[m]
            
            print(f"  {model}: 完成排名审阅")
        except Exception as e:
            print(f"  {model}: 排名审阅失败 - {str(e)}")
        
        _rate_limit_sleep(i)
    
    # 如果排名获取失败，使用默认评分
    if not rankings:
        rankings = {m: {"score": 3, "comment": "默认评分"} for m in MODELS}
    
    # 第三步：主席模型生成最终结果
    final_result = {}
    try:
        messages = _chairman_messages(product_name, model_results, rankings)
        content = _post_chat(MODELS[0], messages, params={"temperature": 0.1, "stream": False})
        final_result = _extract_json(content)
        print(f"  {MODELS[0]}: 完成最终整合")
    except Exception as e:
        print(f"  {MODELS[0]}: 最终整合失败 - {str(e)}")
        # 如果主席模型失败，使用评分最高的结果
        best_model = max(rankings.keys(), key=lambda x: rankings[x].get("score", 0))
        final_result = model_results.get(best_model, {k: "" for k in FIELD_MAPPING.keys()})
    
    return {
        "product_name": product_name,
        "model_results": model_results,
        "rankings": rankings,
        "final_result": final_result,
        "winner_model": MODELS[0]  # 主席模型
    }

def run_from_csv(csv_path: str, output_dir: str = "output", category_cn: str = "食用油"):
    """从CSV文件批量处理"""
    os.makedirs(output_dir, exist_ok=True)
    
    # 读取CSV文件
    products = []
    with open(csv_path, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            barcode = row.get('barcode') or row.get('条码') or ''
            product_name = row.get('product_name') or row.get('商品名称') or ''
            if product_name:
                products.append({
                    'barcode': barcode,
                    'product_name': product_name.strip()
                })
    
    print(f"共读取到 {len(products)} 个商品")
    
    # 处理每个商品
    all_results = []
    for product in products:
        try:
            result = run_for_product(product['product_name'], category_cn)
            result['barcode'] = product['barcode']
            all_results.append(result)
            
            # 保存单个商品的详细结果
            safe_name = product['product_name'].replace('/', '_').replace('\\', '_')
            detail_file = os.path.join(output_dir, f"{product['barcode']}_{safe_name}_detail.json")
            with open(detail_file, 'w', encoding='utf-8') as f:
                json.dump(result, f, ensure_ascii=False, indent=2)
                
        except Exception as e:
            print(f"处理失败 {product['product_name']}: {str(e)}")
            error_result = {
                'barcode': product['barcode'],
                'product_name': product['product_name'],
                'model_results': {m: {k: "" for k in FIELD_MAPPING.keys()} for m in MODELS},
                'rankings': {m: {"score": 0, "comment": "处理失败"} for m in MODELS},
                'final_result': {k: "" for k in FIELD_MAPPING.keys()},
                'winner_model': 'none'
            }
            all_results.append(error_result)
    
    # 生成汇总CSV文件
    summary_file = os.path.join(output_dir, "ner_results_summary.csv")
    with open(summary_file, 'w', encoding='utf-8', newline='') as f:
        writer = csv.writer(f)
        
        # 写入表头
        headers = ['barcode', 'product_name', 'winner_model']
        headers.extend(CHINESE_KEYS)  # 最终结果字段
        writer.writerow(headers)
        
        # 写入数据
        for result in all_results:
            row = [
                result['barcode'],
                result['product_name'],
                result['winner_model']
            ]
            
            # 添加最终结果字段（转换为英文）
            final_result = result['final_result']
            for chinese_key in FIELD_MAPPING.keys():
                row.append(final_result.get(chinese_key, ""))
            
            writer.writerow(row)
    
    # 生成每个模型的单独结果文件
    for model in MODELS:
        model_file = os.path.join(output_dir, f"{model.replace('/', '_')}_results.csv")
        with open(model_file, 'w', encoding='utf-8', newline='') as f:
            writer = csv.writer(f)
            
            # 写入表头
            headers = ['barcode', 'product_name', 'model_name']
            headers.extend(CHINESE_KEYS)
            writer.writerow(headers)
            
            # 写入数据
            for result in all_results:
                row = [
                    result['barcode'],
                    result['product_name'],
                    model
                ]
                
                # 添加该模型的识别结果
                model_result = result['model_results'].get(model, {})
                for chinese_key in FIELD_MAPPING.keys():
                    row.append(model_result.get(chinese_key, ""))
                
                writer.writerow(row)
    
    # 生成投票结果文件
    voting_file = os.path.join(output_dir, "voting_results.csv")
    with open(voting_file, 'w', encoding='utf-8', newline='') as f:
        writer = csv.writer(f)
        
        # 写入表头
        headers = ['barcode', 'product_name']
        for model in MODELS:
            headers.extend([f'{model}_score', f'{model}_comment'])
        writer.writerow(headers)
        
        # 写入数据
        for result in all_results:
            row = [result['barcode'], result['product_name']]
            
            for model in MODELS:
                ranking = result['rankings'].get(model, {"score": 0, "comment": "无数据"})
                row.extend([ranking.get('score', 0), ranking.get('comment', '')])
            
            writer.writerow(row)
    
    print(f"处理完成！结果保存在 {output_dir} 目录中")
    print(f"- 汇总结果: {summary_file}")
    print(f"- 投票结果: {voting_file}")
    for model in MODELS:
        model_filename = f"{model.replace('/', '_')}_results.csv"
        print(f"- {model} 结果: {os.path.join(output_dir, model_filename)}")

if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="食用油商品名称NER识别和专家投票测试")
    parser.add_argument("--product", type=str, default="清美压榨玉米油非转基因5L", help="单个商品名称")
    parser.add_argument("--category", type=str, default="食用油", help="商品类别")
    parser.add_argument("--csv", type=str, default="key_products_new_202511271016.csv", help="CSV文件路径")
    parser.add_argument("--output", type=str, default="output", help="输出目录")
    
    args = parser.parse_args()
    
    if args.csv and os.path.exists(args.csv):
        # 批量处理CSV文件
        run_from_csv(args.csv, args.output, args.category)
    else:
        # 单个商品测试
        result = run_for_product(args.product, args.category)
        print("\n=== 处理结果 ===")
        print(f"商品名称: {result['product_name']}")
        print(f"获胜模型: {result['winner_model']}")
        print(f"最终结果: {json.dumps(result['final_result'], ensure_ascii=False, indent=2)}")
        
        # 保存详细结果
        detail_file = "single_product_detail.json"
        with open(detail_file, 'w', encoding='utf-8') as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        print(f"\n详细结果已保存到: {detail_file}")