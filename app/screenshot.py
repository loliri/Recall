import os
import time
from typing import List, Tuple

import mss
import numpy as np
from PIL import Image

import pillow_avif  # noqa: F401  注册 AVIF 编解码器，使 Image.save 支持 format="AVIF"

from config import screenshots_path, args
from database import insert_entry, insert_monitor_snapshot
from utils import (
    get_active_app_name,
    get_active_window_title,
)
from ocr import extract_text_from_image


def mean_structured_similarity_index(
    img1: np.ndarray, img2: np.ndarray, L: int = 255
) -> float:
    """Calculates the Mean Structural Similarity Index (MSSIM) between two images."""
    K1, K2 = 0.01, 0.03
    C1, C2 = (K1 * L) ** 2, (K2 * L) ** 2

    def rgb2gray(img: np.ndarray) -> np.ndarray:
        return 0.2989 * img[..., 0] + 0.5870 * img[..., 1] + 0.1140 * img[..., 2]

    img1_gray: np.ndarray = rgb2gray(img1)
    img2_gray: np.ndarray = rgb2gray(img2)
    mu1: float = np.mean(img1_gray)
    mu2: float = np.mean(img2_gray)
    sigma1_sq = np.var(img1_gray)
    sigma2_sq = np.var(img2_gray)
    sigma12 = np.mean((img1_gray - mu1) * (img2_gray - mu2))
    ssim_index = ((2 * mu1 * mu2 + C1) * (2 * sigma12 + C2)) / (
        (mu1**2 + mu2**2 + C1) * (sigma1_sq + sigma2_sq + C2)
    )
    return ssim_index


def is_similar(
    img1: np.ndarray, img2: np.ndarray, similarity_threshold: float = 0.9
) -> bool:
    """Checks if two images are similar based on MSSIM."""
    similarity: float = mean_structured_similarity_index(img1, img2)
    return similarity >= similarity_threshold


def take_screenshots() -> Tuple[List[np.ndarray], int]:
    """对当前所有显示器截图。

    Returns:
        (screenshots, monitor_count):
        - screenshots: 实际截到的 numpy 数组列表(RGB)
        - monitor_count: 系统检测到的物理显示器数量(len(sct.monitors) - 1)
        某屏 grab 失败时 screenshots 长度可能 < monitor_count。
    """
    screenshots: List[np.ndarray] = []
    monitor_count: int = 0
    try:
        with mss.mss() as sct:
            # sct.monitors[0] = 所有屏合并视图, [1]=主屏, [2]=副屏...
            monitor_count = max(0, len(sct.monitors) - 1)
            monitor_indices = range(1, len(sct.monitors))

            if args.primary_monitor_only:
                monitor_indices = [1]

            for i in monitor_indices:
                if i >= len(sct.monitors):
                    print(f"Warning: Monitor index {i} out of bounds. Skipping.")
                    continue
                try:
                    sct_img = sct.grab(sct.monitors[i])
                    screenshot = np.array(sct_img)[:, :, [2, 1, 0]]
                    screenshots.append(screenshot)
                except Exception:
                    print(f"Warning: Failed to capture monitor {i}, skipping.")
    except Exception:
        print("Warning: Failed to initialize screen capture.")

    return screenshots, monitor_count


def cleanup_old_data(days: int = 10) -> None:
    """删除超过指定天数的截图文件和数据库记录。"""
    import glob
    from database import delete_old_entries

    cutoff_time = int(time.time()) - (days * 24 * 60 * 60)

    # 删除旧的截图文件（AVIF 与历史 WebP 都要清理）
    for ext in ("avif", "webp"):
        pattern = os.path.join(screenshots_path, f"*.{ext}")
        for filepath in glob.glob(pattern):
            try:
                filename = os.path.basename(filepath)
                timestamp_str = filename.split('.')[0].split('_')[0]  # 提取时间戳
                timestamp = int(timestamp_str)
                if timestamp < cutoff_time:
                    os.remove(filepath)
                    print(f"Deleted old screenshot: {filename}")
            except (ValueError, IndexError, OSError) as e:
                print(f"Error processing file {filepath}: {e}")

    # 删除数据库中的旧记录(同时清理 entries 和 monitor_snapshots)
    delete_old_entries(cutoff_time)


def save_single_screenshot(
    screenshot: np.ndarray, monitor_index: int, timestamp: int
) -> bool:
    """保存单个屏幕的截图。
    
    Args:
        screenshot: 截图的numpy数组
        monitor_index: 显示器索引
        timestamp: 时间戳
        
    Returns:
        是否保存成功
    """
    active_app_name = get_active_app_name() or "Unknown App"
    active_window_title = get_active_window_title() or "Unknown Title"
    
    image = Image.fromarray(screenshot)
    filename = f"{timestamp}_{monitor_index}.avif"
    filepath = os.path.join(screenshots_path, filename)

    try:
        image.save(filepath, format="AVIF", quality=50, speed=8)
        try:
            text = extract_text_from_image(screenshot)
        except Exception as e:
            print(f"Warning: OCR failed for {filename}: {e}")
            text = ""
        insert_entry(timestamp, monitor_index, active_app_name, active_window_title, text=text)
        return True
    except Exception as e:
        print(f"Warning: Failed to save screenshot {filename}: {e}")
        return False


def save_snapshot_batch(
    screenshots: List[np.ndarray], monitor_count: int, force_save: bool = False
) -> List[np.ndarray]:
    """保存一轮截图，并返回本轮截图作为新的比较基线。"""
    if not screenshots:
        return []

    timestamp = int(time.time())
    active_app_name = get_active_app_name() or "Unknown App"
    active_window_title = get_active_window_title() or "Unknown Title"

    insert_monitor_snapshot(timestamp, monitor_count)

    for i, screenshot in enumerate(screenshots):
        image = Image.fromarray(screenshot)
        filename = f"{timestamp}_{i}.avif"
        filepath = os.path.join(screenshots_path, filename)
        try:
            image.save(
                filepath,
                format="AVIF",
                quality=50,
                speed=8,
            )
        except Exception:
            print(f"Warning: Failed to save screenshot {filename}")
            continue

        # 所有屏幕共享同一时刻的前台窗口信息，语义比逐屏独立识别更明确。
        if force_save:
            try:
                text = extract_text_from_image(screenshot)
            except Exception as e:
                print(f"Warning: OCR failed for {filename}: {e}")
                text = ""
            insert_entry(timestamp, i, active_app_name, active_window_title, text=text)

    return [np.copy(screenshot) for screenshot in screenshots]


def record_screenshots_thread():
    """纯截图线程 - 不使用OCR和NLP功能"""
    # 启动时立即保存第一张截图，这样用户打开网页就能看到
    last_screenshots, monitor_count = take_screenshots()
    if last_screenshots:
        last_screenshots = save_snapshot_batch(
            last_screenshots, monitor_count, force_save=True
        )
    
    print("[INFO] Initial screenshot saved, starting monitoring loop...")

    # 记录上次清理时间
    last_cleanup_time = time.time()

    while True:
        # 等待10秒再开始检测
        time.sleep(10)
        
        try:
            screenshots, monitor_count = take_screenshots()
        except Exception:
            print("Warning: take_screenshots failed, retrying next cycle.")
            time.sleep(3)
            continue

        if not screenshots:
            time.sleep(3)
            continue

        # 屏幕数量变化(如插拔/切换双屏)时重置基线，避免索引错位或越界
        if len(screenshots) != len(last_screenshots):
            last_screenshots = save_snapshot_batch(screenshots, monitor_count, force_save=True)
            continue

        # 分别检测每个屏幕，只保存变化的屏幕
        timestamp = int(time.time())
        has_any_change = False
        
        for i, screenshot in enumerate(screenshots):
            if i >= len(last_screenshots):
                # 新增的屏幕，保存它
                save_single_screenshot(screenshot, i, timestamp)
                has_any_change = True
                continue
                
            last_screenshot = last_screenshots[i]
            similarity = mean_structured_similarity_index(screenshot, last_screenshot)
            is_changed = similarity < 0.9
            
            if is_changed:
                print(f"[INFO] Monitor {i} changed (similarity={similarity:.4f}), saving screenshot")
                # 只保存这个变化的屏幕
                if save_single_screenshot(screenshot, i, timestamp):
                    # 更新这个屏幕的基线
                    last_screenshots[i] = np.copy(screenshot)
                    has_any_change = True
        
        # 如果有任何屏幕变化，记录这个时间点的monitor快照
        if has_any_change:
            insert_monitor_snapshot(timestamp, monitor_count)

        # 每小时执行一次清理（3600秒）
        current_time = time.time()
        if current_time - last_cleanup_time >= 3600:
            cleanup_old_data(days=3)
            last_cleanup_time = current_time
