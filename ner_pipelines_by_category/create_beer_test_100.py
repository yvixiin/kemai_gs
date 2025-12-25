import csv

def create_large_test_file(input_csv, output_csv, limit=100):
    try:
        with open(input_csv, 'r', encoding='utf-8-sig') as f:
            reader = csv.reader(f)
            header = next(reader)
            rows = []
            for i, row in enumerate(reader):
                if i >= limit:
                    break
                rows.append(row)
        
        with open(output_csv, 'w', encoding='utf-8-sig', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(header)
            writer.writerows(rows)
            
        print(f"Created {output_csv} with {len(rows)} rows.")
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    create_large_test_file("../category_csv/国产啤酒.csv", "test_beer_100.csv", limit=100)
