import os
import argparse

parser = argparse.ArgumentParser()

parser.add_argument(
    "--storage-path",
    default=None,
    help="Path to store the screenshots and database",
)

parser.add_argument(
    "--primary-monitor-only",
    action="store_true",
    help="Only record the primary monitor",
    default=False,
)

args = parser.parse_args()

# 数据存放根目录 - 可根据需要修改此变量
DATA_ROOT_DIR = os.path.join(os.path.expanduser("~"), "Documents", "Programming", "Recall")


def get_appdata_folder():
    """
    获取应用数据存放目录
    优先使用 DATA_ROOT_DIR 配置的路径
    """
    path = DATA_ROOT_DIR
    if not os.path.exists(path):
        os.makedirs(path)
    return path


if args.storage_path:
    appdata_folder = args.storage_path
    screenshots_path = os.path.join(appdata_folder, "screenshots")
    db_path = os.path.join(appdata_folder, "recall.db")
else:
    appdata_folder = get_appdata_folder()
    db_path = os.path.join(appdata_folder, "recall.db")
    screenshots_path = os.path.join(appdata_folder, "screenshots")

if not os.path.exists(screenshots_path):
    try:
        os.makedirs(screenshots_path)
    except:
        pass
