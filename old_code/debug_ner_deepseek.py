
import asyncio
import aiohttp
import json
import sys

API_KEY = "sk-rxtfeeajhzggovvqowryvuresvyceokafnsfkuvfrojabyot"
API_BASE = "https://api.siliconflow.cn/v1"
CHAT_ENDPOINT = f"{API_BASE}/chat/completions"
MODEL_NAME = "Pro/deepseek-ai/DeepSeek-V3"

PROMPT_TEMPLATE = """你是一个食用油商品数据治理专家。请从以下 {count} 个商品标题中严格提取关键属性。

核心规则（必须严格遵守）：
1. **原文提取**：所有属性值必须在标题中**逐字出现**，禁止删减或修改（例如："浓香型"不能提取为"浓香"，"元宝牌"不能提取为"元宝"）。
2. **品类分离**：严禁将修饰词包含在[品类]中。
   - 错误：品类="胡麻原香食用植物调和油"
   - 正确：子品牌/口味="胡麻原香", 品类="食用植物调和油"
   - 错误：品类="山茶籽香食用植物调和油"
   - 正确：子品牌/口味="山茶籽香", 品类="食用植物调和油"
3. **子品牌识别**：注意识别地名、特殊名词作为子品牌。
   - 示例："黑土地"、"高原"、"开阳"、"金银花" 通常是子品牌或系列。
4. **属性归类**：
   - "鲜胚"、"纯正"、"纯"、"非转基因" 填入 [功能/属性]。
   - "5L"、"500ml" 填入 [规格]。[容量]必须留空。
5. **品牌完整性**：如果品牌词后紧跟"牌"字，必须一起提取（如"元宝牌"）。
6. **完整性覆盖（防丢失）**：理想情况下，所有提取的字段值拼接起来（加上必要的连接词）应能还原商品名称的主体部分。请自我检查：**提取后剩余的词是否包含重要信息？**如果有，请重新分配到合适的字段（如[口味]、[功能]或[子品牌]）。
   - 示例："菜子王四川风味菜籽油5L" -> 提取："菜子王"、"四川风味"、"菜籽油"、"5L"。无遗漏。
   - 示例："金龙鱼纯香营养大豆油5L" -> 若仅提取"金龙鱼"、"大豆油"、"5L"，则丢失"纯香营养"。应将"纯香"归为[口味]，"营养"归为[功能]。

参考示例：
1. 「海天油司令特香花生油4.9L」
{{"品牌": "海天", "子品牌": "油司令", "品类": "花生油", "口味": "特香", "工艺": "", "功能": "", "包装": "", "规格": "4.9L", "产地": "", "等级": ""}}

2. 「西瑞汉中风味压榨原香菜籽油5L」 (汉中风味=口味, 原香=口味(或子品牌,视位置), 压榨=工艺)
{{"品牌": "西瑞", "子品牌": "", "品类": "菜籽油", "口味": "汉中风味", "工艺": "压榨", "功能": "", "包装": "", "规格": "5L", "产地": "", "等级": ""}}
注意：若"原香"紧跟品牌或位于核心位置，可视为子品牌；若作为修饰口味，则为口味。在此例中，DeepSeek倾向于将"原香"视为口味或不提取，但根据用户反馈，需精准提取。

3. 「盘中餐花生原香食用植物调和油5L」 (花生原香=子品牌/口味, 盘中餐=品牌)
{{"品牌": "盘中餐", "子品牌": "花生原香", "品类": "食用植物调和油", "口味": "", "工艺": "", "功能": "", "包装": "", "规格": "5L", "产地": "", "等级": ""}}

4. 「多力黄金3益玉米油5L」
{{"品牌": "多力", "子品牌": "黄金3益", "品类": "玉米油", "口味": "", "工艺": "", "功能": "", "包装": "", "规格": "5L", "产地": "", "等级": ""}}

5. 「金花笙非转基因玉米胚芽油5L」 (非转基因=功能)
{{"品牌": "金花笙", "子品牌": "", "品类": "玉米胚芽油", "口味": "", "工艺": "", "功能": "非转基因", "包装": "", "规格": "5L", "产地": "", "等级": ""}}

待处理商品：
{items_text}

请返回包含所有结果的JSON对象，格式如下：
{{
    "results": [
        {{
            "id": "商品ID",
            "品牌": "", "子品牌": "", "品类": "", "口味": "", "工艺": "", 
            "功能": "", "包装": "", "规格": "", "产地": "", "等级": ""
        }}
    ]
}}
"""

items = [
    {"barcode": "6918125200509", "product_name": "菜家村特香菜籽调和油5L"},
    {"barcode": "6916168616554", "product_name": "鲁花5S压榨一级花生油5L"},
    {"barcode": "6917036980500", "product_name": "绿宝大豆油5L"},
    {"barcode": "6920354000065", "product_name": "西葵葵花油5L"},
    {"barcode": "6920448270008", "product_name": "金浩压榨菜籽油5L"}
]

async def main():
    items_text = "\n".join([f"ID: {item['barcode']}\n标题: {item['product_name']}" for item in items])
    prompt = PROMPT_TEMPLATE.format(count=len(items), items_text=items_text)
    
    payload = {
        "model": MODEL_NAME,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.1,
        "stream": False,
        "response_format": {"type": "json_object"}
    }
    
    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json"
    }
    
    print("Sending request...")
    async with aiohttp.ClientSession() as session:
        async with session.post(CHAT_ENDPOINT, json=payload, headers=headers, timeout=60) as response:
            if response.status == 200:
                data = await response.json()
                content = data["choices"][0]["message"]["content"]
                print("\nRaw Response Content:")
                print(content)
                
                try:
                    clean_content = content.replace("```json", "").replace("```", "").strip()
                    results = json.loads(clean_content)
                    print(f"\nParsed JSON Type: {type(results)}")
                    if isinstance(results, dict):
                         print(f"Dict keys: {results.keys()}")
                    elif isinstance(results, list):
                         print(f"List length: {len(results)}")
                         if len(results) > 0:
                             print(f"First item: {results[0]}")
                except Exception as e:
                    print(f"\nJSON Parse Error: {e}")
            else:
                print(f"Error: {response.status} - {await response.text()}")

if __name__ == "__main__":
    if sys.platform == 'win32':
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(main())
