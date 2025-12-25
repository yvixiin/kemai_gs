#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
食用油商品名称NER识别 (LLM Council 三阶段协作模式 - 批处理优化版)
Stage 1: 多模型并行独立生成 (Batch)
Stage 2: 匿名互评与聚合排名 (Batch)
Stage 3: 主席模型综合输出 (Batch)
"""

import csv
import json
import os
import time
import asyncio
import aiohttp
import random
import re
from typing import Dict, List, Optional, Any, Tuple

# --- 配置部分 ---
MODELS = [
    "Pro/deepseek-ai/DeepSeek-V3",
    "inclusionAI/Ling-flash-2.0",
    "Qwen/Qwen3-8B"
]
CHAIRMAN_MODEL = "Pro/deepseek-ai/DeepSeek-V3"  # 阶段3的主席模型

API_KEY = "sk-rxtfeeajhzggovvqowryvuresvyceokafnsfkuvfrojabyot"
API_BASE = "https://api.siliconflow.cn/v1"
CHAT_ENDPOINT = f"{API_BASE}/chat/completions"

# 字段映射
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
    "model": "model"
}

# 输出CSV列名 (增加聚合评分相关列)
OUTPUT_COLUMNS = [
    "barcode", "product_name", "ai_model", 
    "brand", "sub_brand", "category", "flavor", "extra_flavor", 
    "process", "attribute", "extra_attribute", "package", 
    "spec", "capacity", "origin", "grade", "scene", 
    "quantity", "unit", 
    "rank_score", "rank_comment",  # 单个模型/评审的原始评分
    "agg_rank", "agg_score",       # 聚合后的排名和评分
    "conflict_status"              # 冲突解决状态
]

# --- 提示词模板 ---

NER_PROMPT_TEMPLATE = """对「{product_name}」（类别: {category}）进行NER，返回JSON。

重要原则：**宁缺毋滥**。如果商品名称中没有对应信息，必须留空，**严禁编造**。
**核心约束**：所有提取的字段值，**必须完全等于商品名称中的原词**，禁止无中生有。

核心规则（严禁违反）：
1. 【原文提取】：提取的字段内容必须在「{product_name}」中**逐字出现**。
   - 错误示例：商品名“金龙鱼大豆油”，提取出“非转基因”（原文无此词，属于幻觉）。
   - 正确示例：商品名“金龙鱼大豆油”，功能特性应为空。
2. 【拒绝幻觉】：不要把提示词中的例子（如“非转基因”、“压榨”）填入结果，除非商品名里真有。
3. 【品牌分离】：品牌是厂商（如“海天”），子品牌是系列（如“油司令”）。禁止合并。
4. 【规格专指】：液体/食品体积（5L、500ml）必须填入「规格」。**严禁填入「容量」**（容量仅限电子产品）。**食用油/食品的「容量」字段必须为空**。
5. 【一词一用】：禁止同一关键词在多个字段重复出现。比如说5L出现在规格中，就不要出现在容量中。严格避免提取对用词同时出现多个标签字段中
6. 【格式】：仅返回JSON。

参考示例：
1. 「海天油司令特香花生油4.9L」
{{"品牌": "海天", "子品牌/系列": "油司令", "品类": "花生油", "口味": "特香", "附加口味": "", "加工工艺": "", "功能特性": "", "附加功能特性": "", "包装": "", "规格": "4.9L", "容量": "", "产地": "", "等级": "", "场景": "", "数量": "", "单位": "", "型号": ""}}

2. 「绿宝大豆油5L」 (注意：原文无等级、无工艺、无非转基因，必须留空)
{{"品牌": "绿宝", "子品牌/系列": "", "品类": "大豆油", "口味": "", "附加口味": "", "加工工艺": "", "功能特性": "", "附加功能特性": "", "包装": "", "规格": "5L", "容量": "", "产地": "", "等级": "", "场景": "", "数量": "", "单位": "", "型号": ""}}

3. 「红蜻蜓一级物理压榨菜籽油5L」
{{"品牌": "红蜻蜓", "子品牌/系列": "", "品类": "菜籽油", "口味": "", "附加口味": "", "加工工艺": "物理压榨", "功能特性": "", "附加功能特性": "", "包装": "", "规格": "5L", "容量": "", "产地": "", "等级": "一级", "场景": "", "数量": "", "单位": "", "型号": ""}}

4. 「西瑞汉中风味压榨原香菜籽油5L」 (汉中风味=口味, 原香=附加口味)
{{"品牌": "西瑞", "子品牌/系列": "", "品类": "菜籽油", "口味": "汉中风味", "附加口味": "原香", "加工工艺": "压榨", "功能特性": "", "附加功能特性": "", "包装": "", "规格": "5L", "容量": "", "产地": "", "等级": "", "场景": "", "数量": "", "单位": "", "型号": ""}}

5. 「菜子王四川风味菜籽油5L」 (四川风味=口味)
{{"品牌": "菜子王", "子品牌/系列": "", "品类": "菜籽油", "口味": "四川风味", "附加口味": "", "加工工艺": "", "功能特性": "", "附加功能特性": "", "包装": "", "规格": "5L", "容量": "", "产地": "", "等级": "", "场景": "", "数量": "", "单位": "", "型号": ""}}

6. 「菜家村纯正菜籽油5L」 (纯正=功能特性)
{{"品牌": "菜家村", "子品牌/系列": "", "品类": "菜籽油", "口味": "", "附加口味": "", "加工工艺": "", "功能特性": "纯正", "附加功能特性": "", "包装": "", "规格": "5L", "容量": "", "产地": "", "等级": "", "场景": "", "数量": "", "单位": "", "型号": ""}}

7. 「邦淇100%浓香菜籽油5L」 (100%=功能特性, 浓香=口味)
{{"品牌": "邦淇", "子品牌/系列": "", "品类": "菜籽油", "口味": "浓香", "附加口味": "", "加工工艺": "", "功能特性": "100%", "附加功能特性": "", "包装": "", "规格": "5L", "容量": "", "产地": "", "等级": "", "场景": "", "数量": "", "单位": "", "型号": ""}}

8. 「多力黄金3益玉米油5L」
{{"品牌": "多力", "子品牌/系列": "黄金3益", "品类": "玉米油", "口味": "", "附加口味": "", "加工工艺": "", "功能特性": "", "附加功能特性": "", "包装": "", "规格": "5L", "容量": "", "产地": "", "等级": "", "场景": "", "数量": "", "单位": "", "型号": ""}}
"""


# --- 核心异步网络请求 ---

async def _post_chat_async(session: aiohttp.ClientSession, model: str, messages: List[Dict], params: Optional[Dict] = None, max_retries: int = 1) -> str:
    """异步调用API发送对话请求（带重试）"""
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
    
    for attempt in range(max_retries):
        try:
            async with session.post(CHAT_ENDPOINT, json=payload, headers=headers, timeout=30) as response:
                if response.status == 200:
                    data = await response.json()
                    return data["choices"][0]["message"]["content"]
                
                # 处理 503 (Service Unavailable) 和 429 (Rate Limit)
                if response.status in [503, 429]:
                    text = await response.text()
                    wait_time = 1 + random.uniform(0, 0.5) # 简单的退避策略
                    print(f"  ⚠️ {model} Busy/RateLimit ({response.status}). Retrying in {wait_time:.1f}s...", flush=True)
                    await asyncio.sleep(wait_time)
                    continue
                
                # 其他错误
                text = await response.text()
                print(f"  API Error {model}: {response.status} - {text[:100]}", flush=True)
                return ""
                
        except Exception as e:
            print(f"  API Exception {model}: {str(e)}", flush=True)
            if attempt < max_retries - 1:
                await asyncio.sleep(2)
            else:
                return ""
    
    return ""

def _extract_json(text: str) -> Dict:
    """尝试从文本中提取JSON"""
    if not text:
        return {}
    try:
        return json.loads(text.strip())
    except:
        import re
        try:
            match = re.search(r'\{[\s\S]*\}', text)
            if match:
                return json.loads(match.group())
        except:
            pass
        return {}

# --- 批量化核心流程 ---

async def process_batch_stage1_generation(session: aiohttp.ClientSession, items: List[Dict]) -> Dict[str, List[Dict]]:
    """
    Stage 1 批量优化: 并行生成所有 items 的 NER 结果
    Return: { "model_name": [result_item1, result_item2, ...] }
    """
    batch_results = {model: [{} for _ in items] for model in MODELS}
    
    # 构建所有请求任务
    tasks = []
    for i, item in enumerate(items):
        ner_prompt = NER_PROMPT_TEMPLATE.format(product_name=item['product_name'], category=item['category'])
        messages = [{"role": "user", "content": ner_prompt}]
        for model in MODELS:
            tasks.append((i, model, _post_chat_async(session, model, messages)))
            
    # 执行并发请求
    raw_responses = await asyncio.gather(*[t[2] for t in tasks])
    
    # 解析结果
    for idx, (i, model, _) in enumerate(tasks):
        text = raw_responses[idx]
        batch_results[model][i] = _extract_json(text)
        
    return batch_results

CONFLICT_RESOLUTION_PROMPT = """作为最终决策者，请根据以下多个模型对「{product_name}」的NER识别结果，裁决出最准确的最终结果。

【各模型结果】
{original_results_text}

请综合判断，排除幻觉，确保准确性。
特别规则：
1. 严禁幻觉：提取字段必须在原文中存在。
2. 食用油/食品的「容量」字段必须为空。
3. 仅返回最终JSON结果。"""

async def process_batch_stage2_conflict_resolution(session: aiohttp.ClientSession, items: List[Dict], batch_model_results: Dict[str, List[Dict]]) -> List[Dict]:
    """
    Stage 2 (替代): 主席模型直接裁决冲突
    """
    chairman_tasks = []
    
    # 辅助函数：直接返回结果
    async def _return_immediate(result_text):
        return result_text

    for i, item in enumerate(items):
        current_results = {model: batch_model_results[model][i] for model in MODELS}
        
        # 1. 检查是否一致
        first_res = list(current_results.values())[0]
        is_consistent = all(res == first_res for res in current_results.values())
        
        if is_consistent:
            # 优化：如果完全一致，跳过请求
            # print(f"  [Item {i}] 结果一致，跳过主席裁决")
            first_res["_conflict_status"] = "Consistent (Skipped)"
            chairman_tasks.append(_return_immediate(json.dumps(first_res, ensure_ascii=False)))
            continue

        original_text_lines = []
        for model, res in current_results.items():
            original_text_lines.append(f"模型 [{model}]: {json.dumps(res, ensure_ascii=False)}")
        original_results_text = "\n".join(original_text_lines)
        
        chairman_prompt = CONFLICT_RESOLUTION_PROMPT.format(
            product_name=item['product_name'],
            original_results_text=original_results_text
        )
        
        chairman_tasks.append(_post_chat_async(
            session, 
            CHAIRMAN_MODEL, 
            [{"role": "user", "content": chairman_prompt}], 
            params={"temperature": 0.1, "include_reasoning": False}
        ))
        
    raw_chairman_res = await asyncio.gather(*chairman_tasks)
    
    final_results = []
    for i, text in enumerate(raw_chairman_res):
        final = _extract_json(text)
        if not final:
            # Fallback: 如果主席挂了，默认选第一个模型的结果
            final = batch_model_results[MODELS[0]][i]
            final["_note"] = "Chairman Failed, Fallback to First Model"
        final_results.append(final)
        
    return final_results

async def process_council_batch(session: aiohttp.ClientSession, batch_items: List[Dict], output_csv_path: str, cache: Dict, cache_file: str):
    """
    执行一个 Batch 的优化流程: 生成 -> 主席裁决
    """
    if not batch_items: return

    print(f"📦 批次处理开始: {len(batch_items)} 条记录...", flush=True)
    start_time = time.time()
    
    # Stage 1: 多模型并行生成
    print("  > Stage 1: 多模型生成...", flush=True)
    batch_model_results = await process_batch_stage1_generation(session, batch_items)
    print("  > Stage 1: 完成", flush=True)
    
    # Stage 2: 主席直接裁决
    print("  > Stage 2: 主席裁决...", flush=True)
    batch_final_results = await process_batch_stage2_conflict_resolution(session, batch_items, batch_model_results)
    print("  > Stage 2: 完成", flush=True)
    
    elapsed = time.time() - start_time
    print(f"✅ 批次完成 (耗时 {elapsed:.2f}s)", flush=True)
    
    # 写入结果
    print(f"  > 正在写入CSV: {output_csv_path}", flush=True)
    for i, item in enumerate(batch_items):
        # A. 各模型结果
        for model_name in MODELS:
            ner_res = batch_model_results[model_name][i]
            # 简化：不再有 rank_score/rank_comment，直接留空或写状态
            append_to_csv(
                output_csv_path, 
                item, 
                model_name, 
                ner_res, 
                rank_score="", 
                rank_comment="Raw Generation",
                conflict_status="-"
            )
            
        # B. 主席结果
        final_res = batch_final_results[i]
        conflict_status = final_res.get("_conflict_status", "Resolved")
        # 移除内部使用的 _conflict_status 字段，避免写入 CSV
        if "_conflict_status" in final_res:
            del final_res["_conflict_status"]
            
        append_to_csv(
            output_csv_path, 
            item, 
            "FINAL_CHAIRMAN", 
            final_res, 
            rank_score="N/A", 
            rank_comment="Chairman Resolution",
            conflict_status=conflict_status
        )
        
        # 更新缓存
        item_key = f"{item['barcode']}_{item['product_name']}"
        cache[item_key] = True
        
    # 批量保存缓存
    with open(cache_file, 'w', encoding='utf-8') as f:
        json.dump(cache, f, ensure_ascii=False, indent=2)

# --- 文件与主流程 ---

def read_csv(file_path):
    """读取CSV文件内容"""
    data = []
    encodings = ['utf-8', 'utf-8-sig', 'gbk', 'gb18030', 'ansi']
    for encoding in encodings:
        try:
            with open(file_path, 'r', encoding=encoding, errors='replace') as f:
                reader = csv.DictReader(f)
                if reader.fieldnames is None: continue
                
                barcode_col = next((c for c in reader.fieldnames if "barcode" in c.lower() or "条码" in c), None)
                name_col = next((c for c in reader.fieldnames if "product_name" in c.lower() or "商品名称" in c), None)
                
                if not barcode_col or not name_col: continue

                for row in reader:
                    item_data = {
                        'barcode': row[barcode_col].strip(),
                        'product_name': row[name_col].strip(),
                        'category': "食用油"
                    }
                    if item_data['product_name']:
                        data.append(item_data)
            print(f"成功读取CSV数据，共{len(data)}条记录（使用{encoding}编码）")
            return data
        except UnicodeDecodeError: continue
        except Exception: continue
    raise Exception("无法读取CSV文件")

def append_to_csv(filepath: str, item_info: Dict, model_name: str, ner_result: Dict, rank_score: Any = "", rank_comment: str = "", agg_rank: Any = "", agg_score: Any = "", conflict_status: str = ""):
    """追加一行结果到CSV"""
    file_exists = os.path.exists(filepath)
    
    row = {
        "barcode": item_info['barcode'],
        "product_name": item_info['product_name'],
        "ai_model": model_name,
        "rank_score": rank_score,
        "rank_comment": rank_comment,
        "agg_rank": agg_rank,
        "agg_score": agg_score,
        "conflict_status": conflict_status
    }
    
    # JSON -> CSV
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
        "单位": "unit"
    }
    
    for json_key, csv_col in JSON_TO_CSV.items():
        row[csv_col] = ner_result.get(json_key, "")

    with open(filepath, 'a', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=OUTPUT_COLUMNS)
        if not file_exists:
            writer.writeheader()
        writer.writerow(row)

async def main_async(input_csv_path, output_csv_path):
    """主流程"""
    # 1. 读取数据
    try:
        csv_data = read_csv(input_csv_path)
    except Exception as e:
        print(f"错误: {e}")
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

    # 3. 创建 session 并处理
    connector = aiohttp.TCPConnector(ssl=False, limit=50) 
    
    async with aiohttp.ClientSession(connector=connector, trust_env=True) as session:
        # 过滤掉已处理的 items
        pending_items = []
        for i, item in enumerate(csv_data):
            item_key = f"{item['barcode']}_{item['product_name']}"
            if item_key in cache:
                pass
            else:
                pending_items.append(item)
        
        print(f"剩余待处理任务: {len(pending_items)} 条")
        
        # 批量处理
        BATCH_SIZE = 5 # 每批处理 5 个商品
        
        for i in range(0, len(pending_items), BATCH_SIZE):
            batch = pending_items[i : i + BATCH_SIZE]
            try:
                await process_council_batch(session, batch, output_csv_path, cache, cache_file)
            except Exception as e:
                print(f"⚠️ 批次处理异常: {e}")
                import traceback
                traceback.print_exc()
            
            # 稍微休息
            await asyncio.sleep(0.1)

if __name__ == "__main__":
    import sys
    
    # if sys.platform.startswith('win'):
    #    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

    DEFAULT_INPUT = "key_products_new_202511271016.csv"
    DEFAULT_OUTPUT = "ner_council_results.csv"
    
    if len(sys.argv) > 1:
        input_file = sys.argv[1]
        output_file = sys.argv[2] if len(sys.argv) > 2 else DEFAULT_OUTPUT
    else:
        input_file = DEFAULT_INPUT
        output_file = DEFAULT_OUTPUT
        print("💡 LLM Council 启动 (Batch Mode)...")

    asyncio.run(main_async(input_file, output_file))
