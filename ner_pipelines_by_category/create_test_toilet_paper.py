import pandas as pd

# Try reading with utf-8, if fails, try gbk
try:
    df = pd.read_csv('../category_csv/卫生纸.csv', encoding='utf-8')
except UnicodeDecodeError:
    try:
        df = pd.read_csv('../category_csv/卫生纸.csv', encoding='gbk')
    except UnicodeDecodeError:
        df = pd.read_csv('../category_csv/卫生纸.csv', encoding='utf-8-sig')

# Take first 20 rows
df_head = df.head(20)

# Save to test file with utf-8-sig
df_head.to_csv('test_toilet_paper.csv', index=False, encoding='utf-8-sig')
print("test_toilet_paper.csv created successfully.")
