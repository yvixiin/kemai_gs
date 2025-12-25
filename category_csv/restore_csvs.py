
import os
import shutil

# Directory to process
target_dir = r"c:\Users\Administrator\Desktop\kemai\category_csv"

print(f"Restoring CSVs in {target_dir}...")

moved_count = 0
error_count = 0

# Walk through the directory tree
for root, dirs, files in os.walk(target_dir):
    # Skip the root directory itself in the loop, we only want to move files FROM subdirs TO root
    if root == target_dir:
        continue
        
    for file in files:
        if file.endswith(".csv"):
            src_path = os.path.join(root, file)
            dst_path = os.path.join(target_dir, file)
            
            try:
                # Handle potential name collisions
                if os.path.exists(dst_path):
                    print(f"Warning: {file} already exists in root. Renaming...")
                    base, ext = os.path.splitext(file)
                    counter = 1
                    while os.path.exists(os.path.join(target_dir, f"{base}_{counter}{ext}")):
                        counter += 1
                    dst_path = os.path.join(target_dir, f"{base}_{counter}{ext}")
                
                shutil.move(src_path, dst_path)
                # print(f"Moved {src_path} -> {dst_path}")
                moved_count += 1
            except Exception as e:
                print(f"Error moving {file}: {e}")
                error_count += 1

# Clean up empty directories
print("\nCleaning up empty directories...")
removed_dirs = 0
# Walk bottom-up to remove nested empty dirs
for root, dirs, files in os.walk(target_dir, topdown=False):
    if root == target_dir:
        continue
    try:
        # Check if directory is empty
        if not os.listdir(root):
            os.rmdir(root)
            removed_dirs += 1
            # print(f"Removed empty directory: {root}")
    except Exception as e:
        print(f"Error removing directory {root}: {e}")

print(f"\nRestore complete.")
print(f"Moved {moved_count} CSV files back to root.")
print(f"Removed {removed_dirs} empty directories.")
print(f"Errors: {error_count}")
