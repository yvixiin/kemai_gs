import pymysql
import pymysql.cursors
from tqdm import tqdm
import time

# --- 数据库配置 ---
# 请在此处填写您的数据库连接信息
DB_CONFIG = {
    'host': '192.168.239.131',
    'port': 3306,
    'user': 'root',
    'password': 'Km@666888',
    'database': 'bigdata_main_data2',
    'charset': 'utf8mb4',
    'cursorclass': pymysql.cursors.DictCursor
}

BATCH_SIZE = 2000  # 每次提交的行数

def get_connection():
    return pymysql.connect(**DB_CONFIG)

def migrate_key_products_new():
    """
    分批迁移 key_products_new 数据到 ner_key_product_info
    使用 id 进行分页 (高效)
    """
    print("开始迁移 key_products_new ...")
    conn = get_connection()
    try:
        # 1. 获取 ID 范围
        with conn.cursor() as cursor:
            cursor.execute("SELECT MIN(id) as min_id, MAX(id) as max_id, COUNT(*) as total FROM key_products_new WHERE barcode IS NOT NULL AND barcode != ''")
            res = cursor.fetchone()
            if not res or not res['min_id']:
                print("key_products_new 表为空或没有有效数据。")
                return
            
            min_id = res['min_id']
            max_id = res['max_id']
            total_count = res['total']
            print(f"ID 范围: {min_id} - {max_id}, 总记录数: {total_count}")

        # 2. 分批处理
        current_id = min_id
        with tqdm(total=total_count, desc="Key Products") as pbar:
            while current_id <= max_id:
                # 获取一批数据
                with conn.cursor() as cursor:
                    sql = """
                        SELECT 
                            barcode, product_name, km_level4_cat_name, enterprise_name, 
                            brand_name, item_name, manu_no, manu_name
                        FROM key_products_new 
                        WHERE id >= %s AND id < %s AND barcode IS NOT NULL AND barcode != ''
                    """
                    cursor.execute(sql, (current_id, current_id + BATCH_SIZE))
                    rows = cursor.fetchall()
                
                if not rows:
                    current_id += BATCH_SIZE
                    continue

                # 插入目标表
                with conn.cursor() as cursor:
                    insert_sql = """
                        INSERT INTO ner_key_product_info (
                            barcode, product_name, item_level4_cat_name, enterprise, 
                            brand, item_name, manu_no, manu_name
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                        ON DUPLICATE KEY UPDATE
                            product_name = VALUES(product_name),
                            item_level4_cat_name = VALUES(item_level4_cat_name),
                            enterprise = VALUES(enterprise),
                            brand = VALUES(brand),
                            item_name = VALUES(item_name),
                            manu_no = VALUES(manu_no),
                            manu_name = VALUES(manu_name)
                    """
                    values = [
                        (
                            r['barcode'], r['product_name'], r['km_level4_cat_name'], 
                            r['enterprise_name'], r['brand_name'], r['item_name'], 
                            r['manu_no'], r['manu_name']
                        ) for r in rows
                    ]
                    cursor.executemany(insert_sql, values)
                    conn.commit()
                
                pbar.update(len(rows))
                current_id += BATCH_SIZE
                
    except Exception as e:
        print(f"Error migrating key_products_new: {e}")
        conn.rollback()
    finally:
        conn.close()
    print("key_products_new 迁移完成。\n")

def migrate_dim_third_item_barcode():
    """
    分批迁移 dim_third_item_barcode_20241203 数据到 ner_key_product_info
    由于可能没有 id 索引，使用流式游标 (SSCursor) 读取
    """
    print("开始迁移 dim_third_item_barcode_20241203 ...")
    conn = get_connection()
    try:
        # 获取总数用于进度条
        with conn.cursor() as cursor:
            # 修改：只获取 ner_key_product_info 中存在的 barcode
            # 注意：这里假设 ner_key_product_info 已经有数据了。
            cursor.execute("""
                SELECT COUNT(*) as total 
                FROM dim_third_item_barcode_20241203 d
                INNER JOIN ner_key_product_info n ON d.item_barcode = n.barcode
                WHERE d.item_barcode IS NOT NULL AND d.item_barcode != ''
            """)
            total_count = cursor.fetchone()['total']
            
        # 使用流式游标读取大表 (SSCursor 不支持 fetchmany 且行为特殊，改用标准游标分页获取)
        # 注意：对于非常大的表，标准游标可能会OOM。但由于我们使用了 fetchmany 并且 cursorclass=DictCursor，
        # 其实 fetchmany 在普通游标下并不会节省内存（它是一次性拉取所有数据到客户端内存）。
        # 最好的方式是使用 SSCursor 并逐行处理，或者使用 LIMIT 分页。
        # 鉴于之前 fetchone_dict 报错，我们改用 SSCursor + fetchone() 配合 DictCursor。
        
        # 修正：pymysql SSCursor 不支持 DictCursor。如果要流式读取字典，需要自己封装。
        # 这里改用更稳健的 LIMIT 分页方式，虽然慢一点但不会爆内存且支持 DictCursor。
        
        # 实际上，如果不想改逻辑，可以用 SSCursor 读取 tuple，然后手动映射字段。
        # 这里为了稳健，改用 LIMIT 分页。
        
        current_offset = 0
        pbar = tqdm(total=total_count, desc="Third Party Data")
        
        while current_offset < total_count:
            with conn.cursor() as cursor:
                # 修改：添加 INNER JOIN ner_key_product_info
                sql = """
                    SELECT 
                        d.item_barcode, d.tpp_item_name, d.tpp_category_id, d.tpp_category_name, 
                        d.tpp_brand_id, d.tpp_brand_name, d.type 
                    FROM dim_third_item_barcode_20241203 d
                    INNER JOIN ner_key_product_info n ON d.item_barcode = n.barcode
                    WHERE d.item_barcode IS NOT NULL AND d.item_barcode != ''
                    LIMIT %s, %s
                """
                cursor.execute(sql, (current_offset, BATCH_SIZE))
                rows = cursor.fetchall()
            
            if not rows:
                break
                
            batch_mt = []
            batch_tb = []
            
            for row in rows:
                barcode = row['item_barcode']
                item_name = row['tpp_item_name']
                cat_id = row['tpp_category_id']
                cat_name = row['tpp_category_name']
                brand_id = row['tpp_brand_id']
                brand_name = row['tpp_brand_name']
                source_type = row['type']

                data_tuple = (item_name, cat_id, cat_name, brand_id, brand_name, barcode)

                if source_type == 2: # 美团
                    batch_mt.append(data_tuple)
                elif source_type == 3: # 淘宝
                    batch_tb.append(data_tuple)
            
            # 批量插入
            if batch_mt:
                flush_batch(conn, batch_mt, 'mt')
            if batch_tb:
                flush_batch(conn, batch_tb, 'tb')
            
            pbar.update(len(rows))
            current_offset += BATCH_SIZE
            
        pbar.close()

    except Exception as e:
        print(f"Error migrating dim_third: {e}")
        import traceback
        traceback.print_exc()
    finally:
        conn.close()
    print("dim_third_item_barcode_20241203 迁移完成。")

def flush_batch(conn, batch, prefix):
    if not batch:
        return
    
    # 构造 SQL
    # batch format: (name, cat_id, cat_name, brand_id, brand_name, barcode)
    # prefix: 'mt' or 'tb'
    
    fields = [
        f"{prefix}_item_name",
        f"{prefix}_category_id",
        f"{prefix}_category_name",
        f"{prefix}_brand_id",
        f"{prefix}_brand_name"
    ]
    
    # VALUES (%s, %s, %s, %s, %s, %s) -> last is barcode
    # But insert syntax: INSERT INTO table (cols..., barcode) VALUES (...)
    
    sql = f"""
        INSERT INTO ner_key_product_info (
            {fields[0]}, {fields[1]}, {fields[2]}, {fields[3]}, {fields[4]}, barcode
        ) VALUES (%s, %s, %s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE
            {fields[0]} = IF(VALUES({fields[0]}) IS NOT NULL AND VALUES({fields[0]}) != '', VALUES({fields[0]}), {fields[0]}),
            {fields[1]} = IF(VALUES({fields[1]}) IS NOT NULL AND VALUES({fields[1]}) != '', VALUES({fields[1]}), {fields[1]}),
            {fields[2]} = IF(VALUES({fields[2]}) IS NOT NULL AND VALUES({fields[2]}) != '', VALUES({fields[2]}), {fields[2]}),
            {fields[3]} = IF(VALUES({fields[3]}) IS NOT NULL AND VALUES({fields[3]}) != '', VALUES({fields[3]}), {fields[3]}),
            {fields[4]} = IF(VALUES({fields[4]}) IS NOT NULL AND VALUES({fields[4]}) != '', VALUES({fields[4]}), {fields[4]})
    """
    
    with conn.cursor() as cursor:
        cursor.executemany(sql, batch)
        conn.commit()

if __name__ == "__main__":
    print("Starting migration...")
    
    # 检查配置
    if DB_CONFIG['user'] == 'root' and DB_CONFIG['password'] == 'password':
        print("警告: 检测到默认数据库配置。请在代码中修改 DB_CONFIG 后再运行。")
        # 可以在这里添加 input() 让用户确认，但在非交互式环境中可能会卡住
        # print("请修改脚本中的 DB_CONFIG 变量。")
    
    # 1. 迁移主表
    # migrate_key_products_new() # 已完成
    
    # 2. 迁移第三方数据
    migrate_dim_third_item_barcode()
    
    print("All done.")
