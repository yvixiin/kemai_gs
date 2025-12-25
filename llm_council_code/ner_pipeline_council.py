#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
食用油商品名称NER识别 (LLM Council 三阶段协作模式)
Stage 1: 多模型并行独立生成
Stage 2: 匿名互评与聚合排名
Stage 3: 主席模型综合输出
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
    "Qwen/Qwen3-8B",
    "THUDM/glm-4-9b-chat"
]
CHAIRMAN_MODEL = "Pro/deepseek-ai/DeepSeek-V3"  # 阶段3的主席模型

API_KEY = "sk-agxadtgwxnvbdvzfwvgtxfzwvckbyfydjqpmjpveykioumba"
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
    "model": "model_name"
}

# 输出CSV列名 (增加聚合评分相关列)
OUTPUT_COLUMNS = [
    "barcode", "product_name", "ai_model", 
    "brand", "sub_brand", "category", "flavor", "extra_flavor", 
    "process", "attribute", "extra_attribute", "package", 
    "spec", "capacity", "origin", "grade", "scene", 
    "quantity", "unit", 
    "rank_score", "rank_comment",  # 单个模型/评审的原始评分
    "agg_rank", "agg_score"        # 聚合后的排名和评分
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

4. 「多力黄金3益玉米油5L」
{{"品牌": "多力", "子品牌/系列": "黄金3益", "品类": "玉米油", "口味": "", "附加口味": "", "加工工艺": "", "功能特性": "", "附加功能特性": "", "包装": "", "规格": "5L", "容量": "", "产地": "", "等级": "", "场景": "", "数量": "", "单位": "", "型号": ""}}
"""

RANKING_PROMPT_TEMPLATE = """作为评审专家，请对「{product_name}」的以下匿名NER结果进行评估：

{anonymous_results_text}

请从以下维度进行评审：
1. **幻觉检测**（最重要）：检查提取的字段值是否在商品名称原文本中存在？如果原文没有，却被提取出来（如原文没写“非转基因”却提取了），必须严厉扣分。
2. 实体提取准确性：是否遗漏或错误提取？
3. 一词一用合规性：字段归类是否准确？
4. 核心规则遵守：食用油的“容量”字段是否为空（必须为空）？

请返回JSON格式结果，Key为匿名标签（如"Response A"），包含rank(1-3, 1为最好), score(1-5), comment(评语)：
示例：
{{
    "Response A": {{"rank": 1, "score": 5, "comment": "是否符合一词一用合规性提取准确，无幻觉，符合原文..."}},
    "Response B": {{"rank": 2, "score": 2, "comment": "严重幻觉，原文无'非转基因'却提取了..."}}
}}
仅返回JSON，不要其他废话。"""

SYNTHESIZE_PROMPT_TEMPLATE = """作为大模型主席，请综合以下信息生成「{product_name}」的最终最优NER结果。

【各模型原始结果】
{original_results_text}

【聚合评审意见】
{aggregated_review_text}

请结合排名靠前的结果优点，生成最终JSON。
**特别强制规则**：
1. **严禁幻觉**：最终结果的每一个字段值，都必须是商品名称原文中存在的词（除了品类）。如果原文没有该信息，必须留空。
2. **容量清空**：食用油/食品的「容量」字段必须为空字符串。
3. **品类精确**：「品类」必须是具体油种。

仅返回最终JSON结果。"""


# --- 核心异步网络请求 ---

async def _post_chat_async(session: aiohttp.ClientSession, model: str, messages: List[Dict], params: Optional[Dict] = None) -> str:
    """异步调用API发送对话请求"""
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
        # 禁用代理，防止SSL错误 (aiohttp usage: trust_env=False or proxy=None usually)
        # 这里通过 session 初始化时控制或直接请求
        async with session.post(CHAT_ENDPOINT, json=payload, headers=headers, timeout=60) as response:
            if response.status != 200:
                text = await response.text()
                print(f"  API Error {model}: {response.status} - {text[:100]}")
                return ""
            data = await response.json()
            return data["choices"][0]["message"]["content"]
    except Exception as e:
        print(f"  API Exception {model}: {str(e)}")
        return ""

def _extract_json(text: str) -> Dict:
    """尝试从文本中提取JSON"""
    if not text:
        return {}
    try:
        # 尝试直接解析
        return json.loads(text.strip())
    except:
        import re
        try:
            # 寻找最外层 {}
            match = re.search(r'\{[\s\S]*\}', text)
            if match:
                return json.loads(match.group())
        except:
            pass
        return {}

# --- 辅助逻辑 ---

def anonymize_model_results(model_results: Dict[str, Dict]) -> Tuple[Dict[str, Dict], Dict[str, str]]:
    """
    匿名化处理
    Return: (anonymous_results, label_to_model_map)
    e.g. ({"Response A": {...}}, {"Response A": "inclusionAI/..."})
    """
    labels = ["Response A", "Response B", "Response C"]
    # 确保有足够的标签，虽然这里固定3个模型
    items = list(model_results.items())
    random.shuffle(items) # 打乱顺序
    
    anonymous_results = {}
    label_to_model = {}
    
    for i, (model_name, result) in enumerate(items):
        if i < len(labels):
            label = labels[i]
            anonymous_results[label] = result
            label_to_model[label] = model_name
            
    return anonymous_results, label_to_model

def calculate_aggregate_rankings(reviews: Dict[str, Dict], label_to_model: Dict[str, str]) -> Dict[str, Dict]:
    """
    计算聚合排名
    reviews: { "reviewer_model_name": { "Response A": {"score": 5, ...}, ... } }
    Return: { "model_name": {"avg_score": 4.5, "avg_rank": 1.2, "raw_reviews": [...]} }
    """
    agg_stats = {model: {"scores": [], "ranks": [], "comments": []} for model in label_to_model.values()}
    
    for reviewer, review_content in reviews.items():
        for label, stats in review_content.items():
            real_model = label_to_model.get(label)
            if real_model and real_model in agg_stats:
                # 兼容处理，防止解析出的score不是数字
                try:
                    score = float(stats.get("score", 0))
                    rank = float(stats.get("rank", 99))
                except:
                    score = 0
                    rank = 99
                
                agg_stats[real_model]["scores"].append(score)
                agg_stats[real_model]["ranks"].append(rank)
                agg_stats[real_model]["comments"].append(f"[{reviewer}]: {stats.get('comment', '')}")

    final_agg = {}
    for model, data in agg_stats.items():
        scores = data["scores"]
        ranks = data["ranks"]
        final_agg[model] = {
            "avg_score": sum(scores) / len(scores) if scores else 0,
            "avg_rank": sum(ranks) / len(ranks) if ranks else 99,
            "comments_text": " | ".join(data["comments"])
        }
    return final_agg

# --- 三阶段核心流程 ---

async def process_single_item_council(session: aiohttp.ClientSession, product_name: str, category_cn: str = "食用油") -> Dict:
    """
    LLM Council 三阶段处理流程
    """
    
    # --- Stage 1: 多模型并行独立生成 ---
    # print(f"  > Stage 1: Generation...")
    ner_tasks = []
    ner_prompt = NER_PROMPT_TEMPLATE.format(product_name=product_name, category=category_cn)
    messages = [{"role": "user", "content": ner_prompt}]
    
    for model in MODELS:
        ner_tasks.append(_post_chat_async(session, model, messages))
    
    ner_responses_text = await asyncio.gather(*ner_tasks)
    
    model_results = {}
    for i, model in enumerate(MODELS):
        model_results[model] = _extract_json(ner_responses_text[i])

    # --- Stage 2: 匿名互评与聚合排名 ---
    # print(f"  > Stage 2: Peer Review...")
    anon_results, label_to_model = anonymize_model_results(model_results)
    
    # 构建匿名结果文本供评审
    anon_text_lines = []
    for label, res in anon_results.items():
        anon_text_lines.append(f"【{label}】:\n{json.dumps(res, ensure_ascii=False)}")
    anonymous_results_text = "\n\n".join(anon_text_lines)
    
    ranking_prompt_content = RANKING_PROMPT_TEMPLATE.format(
        product_name=product_name, 
        anonymous_results_text=anonymous_results_text
    )
    ranking_messages = [{"role": "user", "content": ranking_prompt_content}]
    
    # 3个模型并行互评
    review_tasks = []
    for model in MODELS:
        review_tasks.append(_post_chat_async(session, model, ranking_messages, params={"temperature": 0.3}))
    
    review_responses_text = await asyncio.gather(*review_tasks)
    
    reviews = {}
    for i, model in enumerate(MODELS):
        reviews[model] = _extract_json(review_responses_text[i])
        
    # 计算聚合信息
    agg_info = calculate_aggregate_rankings(reviews, label_to_model)
    
    # --- Stage 3: 主席模型综合 ---
    # print(f"  > Stage 3: Chairman Synthesis...")
    
    # 准备主席输入
    # 1. 原始结果 (带模型名，方便主席参考谁是好的)
    original_text_lines = []
    for model, res in model_results.items():
        stats = agg_info.get(model, {})
        original_text_lines.append(f"模型 [{model}] (均分: {stats.get('avg_score',0):.1f}, 均排: {stats.get('avg_rank',99):.1f}):\n{json.dumps(res, ensure_ascii=False)}")
    original_results_text = "\n".join(original_text_lines)
    
    # 2. 聚合评审意见
    agg_review_lines = []
    for model, stats in agg_info.items():
        agg_review_lines.append(f"对模型 [{model}] 的评价汇总: {stats.get('comments_text','')}")
    aggregated_review_text = "\n".join(agg_review_lines)
    
    chairman_prompt_content = SYNTHESIZE_PROMPT_TEMPLATE.format(
        product_name=product_name,
        original_results_text=original_results_text,
        aggregated_review_text=aggregated_review_text
    )
    
    chairman_res_text = await _post_chat_async(
        session, 
        CHAIRMAN_MODEL, 
        [{"role": "user", "content": chairman_prompt_content}], 
        params={"temperature": 0.1}
    )
    final_result = _extract_json(chairman_res_text)
    
    # 容错：如果主席失败，取聚合排名第一的结果
    if not final_result:
        # 找 avg_rank 最小的
        sorted_models = sorted(agg_info.items(), key=lambda x: x[1]['avg_rank'])
        if sorted_models:
            best_model = sorted_models[0][0]
            final_result = model_results.get(best_model, {})
            final_result["_note"] = f"Chairman Failed, Fallback to {best_model}"

    return {
        "model_results": model_results,
        "agg_info": agg_info,
        "final_result": final_result,
        "raw_reviews": reviews # 调试用，或写入详情
    }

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

def append_to_csv(filepath: str, item_info: Dict, model_name: str, ner_result: Dict, rank_score: Any = "", rank_comment: str = "", agg_rank: Any = "", agg_score: Any = ""):
    """追加一行结果到CSV"""
    file_exists = os.path.exists(filepath)
    
    row = {
        "barcode": item_info['barcode'],
        "product_name": item_info['product_name'],
        "ai_model": model_name,
        "rank_score": rank_score,
        "rank_comment": rank_comment,
        "agg_rank": agg_rank,
        "agg_score": agg_score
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

    total_items = len(csv_data)
    
    # 3. 创建 session 并处理
    # 禁用 SSL 验证 (trust_env=False 忽略环境变量代理, verify_ssl=False 不验证证书)
    # 根据用户之前的 requests 经验 proxies=None，aiohttp 默认读取环境变量
    connector = aiohttp.TCPConnector(ssl=False) 
    processed_count = 0
    async with aiohttp.ClientSession(connector=connector, trust_env=True) as session:
        for i, item in enumerate(csv_data):
            # if processed_count >= 20:
            #     print("🛑 已处理20条，停止运行...")
            #     break

            item_key = f"{item['barcode']}_{item['product_name']}"
            
            if item_key in cache:
                print(f"[{i + 1}/{total_items}] ♻️  跳过: {item['product_name']}")
                continue
            
            processed_count += 1
            print(f"[{i + 1}/{total_items}] 🚀 处理中 (Council Mode): {item['product_name']}")
            
            try:
                # 执行核心流程
                start_time = time.time()
                full_res = await process_single_item_council(session, item['product_name'], item['category'])
                elapsed = time.time() - start_time
                
                # 写入结果
                # A. 写入各模型的独立结果 (包含聚合评分)
                model_results = full_res["model_results"]
                agg_info = full_res["agg_info"]
                
                for model_name in MODELS:
                    ner_res = model_results.get(model_name, {})
                    stats = agg_info.get(model_name, {})
                    
                    # 为了展示，我们可以把该模型收到的评语拼一下，或者只留空，
                    # 也可以把 aggregated comments 放在 rank_comment 里
                    # 这里把 "聚合后的评语" 放在 rank_comment
                    
                    append_to_csv(
                        output_csv_path, 
                        item, 
                        model_name, 
                        ner_res, 
                        rank_score=f"{stats.get('avg_score',0):.1f}", 
                        rank_comment=stats.get('comments_text', "")[:500], # 截断防止太长
                        agg_rank=f"{stats.get('avg_rank',99):.1f}",
                        agg_score=f"{stats.get('avg_score',0):.1f}"
                    )

                # B. 写入主席最终结果
                final_res = full_res["final_result"]
                append_to_csv(
                    output_csv_path, 
                    item, 
                    "FINAL_CHAIRMAN", 
                    final_res, 
                    rank_score="N/A", 
                    rank_comment="LLM Council Synthesis",
                    agg_rank="Top",
                    agg_score="Top"
                )
                
                print(f"   ✅ 完成 (耗时 {elapsed:.2f}s)")

                # 更新缓存
                cache[item_key] = True
                with open(cache_file, 'w', encoding='utf-8') as f:
                    json.dump(cache, f, ensure_ascii=False, indent=2)

            except Exception as e:
                print(f"   ❌ 失败: {str(e)}")
                import traceback
                traceback.print_exc()

if __name__ == "__main__":
    import sys
    
    # Windows下 asyncio 循环策略调整
    if sys.platform.startswith('win'):
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

    DEFAULT_INPUT = "key_products_new_202511271016.csv"
    DEFAULT_OUTPUT = "ner_council_results.csv"
    
    if len(sys.argv) > 1:
        input_file = sys.argv[1]
        output_file = sys.argv[2] if len(sys.argv) > 2 else DEFAULT_OUTPUT
    else:
        input_file = DEFAULT_INPUT
        output_file = DEFAULT_OUTPUT
        print("💡 IDE模式启动...")

    asyncio.run(main_async(input_file, output_file))

# --- 修改点说明 ---
# 1. 新增功能：LLM Council 三阶段协作（独立生成 -> 匿名互评 -> 主席综合）。
# 2. 核心函数：
#    - process_single_item_council: 统筹三阶段逻辑。
#    - anonymize_model_results: 结果匿名化。
#    - calculate_aggregate_rankings: 计算平均分与平均排名。
# 3. 技术栈变更：
#    - 引入 asyncio + aiohttp 实现 Stage 1 和 Stage 2 的内部并行调用。
#    - 保持了原有的 CSV 读写和 Cache 逻辑。
