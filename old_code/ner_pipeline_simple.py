#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
食用油商品名称NER识别 (对比模式 + 排名整合)
"""

import csv
import json
import os
import time
import requests
from typing import Dict, List, Optional

# --- 配置部分 ---
MODELS = [
    "inclusionAI/Ling-flash-2.0",
    "Qwen/Qwen3-8B",
    "THUDM/glm-4-9b-chat"
]
API_KEY = "sk-rxtfeeajhzggovvqowryvuresvyceokafnsfkuvfrojabyot"
API_BASE = "https://api.siliconflow.cn/v1"
CHAT_ENDPOINT = f"{API_BASE}/chat/completions"

# 字段映射 (User Request: brand, sub_brand, category, ...)
FIELD_MAPPING = {
    "brand": "brand_name",
    "sub_brand": "sub_brand",
    "category": "category",
    "flavor": "flavor",
    "extra_flavor": "extra_flavor",
    "process": "process",
    "attribute": "attribute",
    "extra_attribute": "extra_attribute",
    "package": "package",
    "spec": "spec",
    "capacity": "capacity",
    "origin": "origin",
    "grade": "grade",
    "scene": "scene",
    "quantity": "quantity",
    "unit": "unit",
    "model": "model_name"
}

# 输出CSV列名 (增加 rank_score, rank_comment)
OUTPUT_COLUMNS = [
    "barcode", "product_name", "ai_model", 
    "brand", "sub_brand", "category", "flavor", "extra_flavor", 
    "process", "attribute", "extra_attribute", "package", 
    "spec", "capacity", "origin", "grade", "scene", 
    "quantity", "unit", "model",
    "rank_score", "rank_comment"  # 新增排名信息列
]

# --- 核心逻辑函数 ---

def _post_chat(model: str, messages: List[Dict], params: Optional[Dict] = None) -> str:
    """调用API发送对话请求"""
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
        # 禁用代理，防止SSL错误
        response = requests.post(
            CHAT_ENDPOINT, 
            headers=headers, 
            json=payload, 
            timeout=60,
            proxies={"http": None, "https": None}
        )
        response.raise_for_status()
        return response.json()["choices"][0]["message"]["content"]
    except Exception as e:
        print(f"  API调用失败 {model}: {str(e)}")
        raise

def _extract_json(text: str) -> Dict:
    """尝试从文本中提取JSON"""
    try:
        return json.loads(text.strip())
    except:
        import re
        try:
            match = re.search(r'\{[^{}]*"品牌"[^{}]*\}', text)
            if match:
                return json.loads(match.group())
        except:
            pass
        return {}

def _get_prompts(product_name: str, category: str = "食用油"):
    """生成各类提示词"""
    ner_prompt = f"""对「{product_name}」（类别: {category}）进行NER，返回JSON：
{{"品牌":"","子品牌/系列":"","品类":"","口味":"","附加口味":"","加工工艺":"","功能特性":"","附加功能特性":"","包装":"","规格":"","容量":"","产地":"","等级":"","场景":"","数量":"","单位":"","型号":""}}
要求：一词一用，保持完整语义，仅返回JSON。"""
    return [{"role": "user", "content": ner_prompt}]

def _ranking_prompt(product_name: str, model_results: Dict) -> List[Dict]:
    results_text = "\n".join([f"{m}的结果：\n{json.dumps(r, ensure_ascii=False)}" for m, r in model_results.items()])
    prompt = f"""作为评审专家，请对「{product_name}」的NER结果进行排名。
{results_text}
请返回JSON格式的排名，包含每个模型的评分(1-5)和评语：
{{"inclusionAI/Ling-flash-2.0": {{"score": 4, "comment": "..."}}, ...}}"""
    return [{"role": "user", "content": prompt}]

def _chairman_prompt(product_name: str, model_results: Dict, rankings: Dict) -> List[Dict]:
    results_text = "\n".join([f"{m}的结果：\n{json.dumps(r, ensure_ascii=False)}" for m, r in model_results.items()])
    rankings_text = "\n".join([f"{m}: {r.get('score',0)}分" for m, r in rankings.items()])
    prompt = f"""作为大模型主席，请综合信息生成「{product_name}」的最终NER结果。
{results_text}
{rankings_text}
请仅返回最终JSON结果。"""
    return [{"role": "user", "content": prompt}]

def process_single_item_full(product_name: str, category_cn: str = "食用油") -> Dict:
    """处理单个商品：NER -> 排名 -> 整合"""
    # 1. 各模型识别
    model_results = {}
    for model in MODELS:
        try:
            content = _post_chat(model, _get_prompts(product_name, category_cn))
            res = _extract_json(content)
            model_results[model] = res
        except:
            model_results[model] = {} 
        time.sleep(0.5)

    # 2. 排名 (使用第一个模型作为裁判)
    rankings = {}
    try:
        content = _post_chat(MODELS[0], _ranking_prompt(product_name, model_results), params={"temperature": 0.3})
        rankings = _extract_json(content)
    except:
        rankings = {m: {"score": 0, "comment": "Ranking Failed"} for m in MODELS}

    # 3. 最终整合
    final_result = {}
    try:
        content = _post_chat(MODELS[0], _chairman_prompt(product_name, model_results, rankings), params={"temperature": 0.1})
        final_result = _extract_json(content)
    except:
        final_result = {}

    return {
        "model_results": model_results,
        "rankings": rankings,
        "final_result": final_result
    }

# --- 辅助函数 ---

def read_csv(file_path):
    """读取CSV文件内容，支持多种编码"""
    data = []
    encodings = ['utf-8', 'utf-8-sig', 'gbk', 'gb18030', 'ansi']
    
    for encoding in encodings:
        try:
            with open(file_path, 'r', encoding=encoding, errors='replace') as f:
                reader = csv.DictReader(f)
                if reader.fieldnames is None:
                    continue
                
                # 智能匹配列名
                barcode_col = next((c for c in reader.fieldnames if "barcode" in c.lower() or "条码" in c), None)
                name_col = next((c for c in reader.fieldnames if "product_name" in c.lower() or "商品名称" in c), None)
                
                if not barcode_col or not name_col:
                    continue

                for row in reader:
                    item_data = {
                        'barcode': row[barcode_col].strip(),
                        'product_name': row[name_col].strip(),
                        'category': "食用油"
                    }
                    if item_data['product_name']: # 忽略空名称
                        data.append(item_data)

            print(f"成功读取CSV数据，共{len(data)}条记录（使用{encoding}编码）")
            return data

        except UnicodeDecodeError:
            continue
        except Exception:
            continue

    raise Exception("无法读取CSV文件，请检查文件格式和编码")

def append_to_csv(filepath: str, item_info: Dict, model_name: str, ner_result: Dict, rank_info: Dict = None):
    """追加一行结果到CSV"""
    file_exists = os.path.exists(filepath)
    
    # 准备行数据
    row = {
        "barcode": item_info['barcode'],
        "product_name": item_info['product_name'],
        "ai_model": model_name,
        "rank_score": rank_info.get("score", "") if rank_info else "",
        "rank_comment": rank_info.get("comment", "") if rank_info else ""
    }
    
    # 映射JSON Key -> CSV Column
    JSON_TO_CSV = {
        "品牌": "brand",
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
        "型号": "model"
    }
    
    for json_key, csv_col in JSON_TO_CSV.items():
        row[csv_col] = ner_result.get(json_key, "")

    with open(filepath, 'a', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=OUTPUT_COLUMNS)
        if not file_exists:
            writer.writeheader()
        writer.writerow(row)

def main(input_csv_path, output_csv_path="model_comparison_results.csv"):
    """主函数"""
    try:
        # 1. 读取数据
        csv_data = read_csv(input_csv_path)
        if not csv_data:
            print("没有读取到有效数据")
            return

        print(f"开始处理，共{len(csv_data)}条记录...")
        print(f"结果将实时写入: {output_csv_path}")

        # 2. 加载缓存
        cache_file = "ner_cache_full.json"
        cache = {}
        if os.path.exists(cache_file):
            try:
                with open(cache_file, 'r', encoding='utf-8') as f:
                    cache = json.load(f)
                print(f"从缓存加载了{len(cache)}条结果")
            except:
                pass

        total_items = len(csv_data)
        
        for i, item in enumerate(csv_data):
            item_key = f"{item['barcode']}_{item['product_name']}"
            
            # 检查缓存
            if item_key in cache:
                print(f"[{i + 1}/{total_items}] ♻️  跳过已处理: {item['product_name']}")
                continue

            print(f"[{i + 1}/{total_items}] 🚀 正在处理: {item['product_name']}")
            
            try:
                # 运行完整流程 (NER + Ranking + Chairman)
                full_res = process_single_item_full(item['product_name'], item['category'])
                
                # 写入 3 个模型的结果 + 排名信息
                for model_name in MODELS:
                    ner_res = full_res["model_results"].get(model_name, {})
                    rank_res = full_res["rankings"].get(model_name, {})
                    append_to_csv(output_csv_path, item, model_name, ner_res, rank_res)
                
                # 写入 最终整合结果 (作为第4条数据)
                final_res = full_res["final_result"]
                append_to_csv(output_csv_path, item, "FINAL_AGGREGATION", final_res, {"score": "N/A", "comment": "Chairman Result"})
                
                # 更新缓存
                cache[item_key] = True 
                with open(cache_file, 'w', encoding='utf-8') as f:
                    json.dump(cache, f, ensure_ascii=False, indent=2)

            except Exception as e:
                print(f"❌ 处理失败: {item['product_name']}, 错误: {str(e)}")

    except Exception as e:
        print(f"程序运行出错: {str(e)}")

if __name__ == "__main__":
    import sys
    
    # 默认配置
    DEFAULT_INPUT = "key_products_new_202511271016.csv"
    DEFAULT_OUTPUT = "model_comparison_results.csv"
    
    if len(sys.argv) > 1:
        input_file = sys.argv[1]
        output_file = sys.argv[2] if len(sys.argv) > 2 else DEFAULT_OUTPUT
    else:
        input_file = DEFAULT_INPUT
        output_file = DEFAULT_OUTPUT
        print("💡 IDE模式启动...")

    main(input_file, output_file)
