from concurrent.futures import ThreadPoolExecutor
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from urllib.parse import urlparse
from bs4 import BeautifulSoup
from itertools import islice
from tqdm import tqdm
import subprocess
import datetime
import requests
import chardet
import time
import csv
import os


# 配置 Chrome 路径（根据实际路径修改）
chrome_path = r"chrome-win64\chrome.exe"  # Windows 默认路径
chromedriver_path = "chromedriver-win64/chromedriver.exe"  # 替换为你的 chromedriver 路径

# 设置 Selenium WebDriver 配置
def create_driver():
    options = Options()
    options.binary_location = chrome_path  # 指定 Chrome 二进制路径
    options.add_argument("--headless")  # 可选：无头模式（不显示浏览器界面）
    options.add_argument("--disable-gpu")  # 禁用 GPU 加速
    options.add_argument("--no-sandbox")  # Linux 系统需要此选项
    service = Service(executable_path=chromedriver_path)
    return webdriver.Chrome(service=service, options=options)

def fetch_page_content(url):
    """
    使用 requests 模拟浏览器获取页面内容
    :param url: 目标 URL
    :return: BeautifulSoup 对象
    """
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/113.0.0.0 Safari/537.36"
    }
    response = requests.get(url, headers=headers)
    response.raise_for_status()  # 如果请求失败则抛出异常
    html_content = response.text
    soup = BeautifulSoup(html_content, 'html.parser')
    return soup

def extract_links_from_url(url, printid=1):
    # driver = create_driver()
    output_dit = {}  # 用于存储输出结果
    try:
        # 解析 URL
        parsed_url = urlparse(url)
        protocol = parsed_url.scheme  # 提取协议
        domain = parsed_url.netloc    # 提取域名
        suffix = parsed_url.path      # 提取后缀（域名后的路径）

        # 移除特殊后缀
        if ".html" in suffix:
            suffix = suffix.replace(suffix.split("/")[-1], "")

        output_dit["domain"] = domain  # 将域名存储到字典中
        output_dit["suffix"] = suffix  # 将后缀存储到字典中
        output_dit["protocol"] = protocol  # 将协议存储到字典中


        # # 打开目标网页
        # driver.get(url)

        # # 获取页面 HTML 内容
        # html_content = driver.page_source

        # # 使用 BeautifulSoup 解析 HTML 内容
        # soup = BeautifulSoup(html_content, 'html.parser')

        # 使用aria2c下载文件
        user_agent = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/113.0.0.0 Safari/537.36"
        headers = f"User-Agent: {user_agent}"
        output_filename = "temp.html"  # 指定下载后的文件名
        if os.path.exists(output_filename):
            os.remove(output_filename)  # 删除已存在的文件

        # 直接通过命令行参数传递 URL、请求头和文件名
        subprocess.run(
            [
                "aria2c",
                url,
                f"--header={headers}",  # 添加请求头
                f"--out={output_filename}",  # 指定文件名
                "--max-concurrent-downloads=12",
                "--quiet=true"
            ],
            shell=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        # 检测文件编码
        with open(output_filename, "rb") as file:
            raw_data = file.read()
            detected_encoding = chardet.detect(raw_data)["encoding"]

        # 打开文件并读取内容
        with open(output_filename, "r", encoding=detected_encoding) as file:
            html_content = file.read()

        # 使用 BeautifulSoup 解析 HTML 内容
        soup = BeautifulSoup(html_content, 'html.parser')
        # 提取标题
        book_name_meta = soup.find("meta", property="og:novel:book_name")
        output_dit["book_name"] = book_name_meta["content"] if book_name_meta else "未找到标题"

        # 提取简介
        description_meta = soup.find("meta", property="og:description")
        output_dit["description"] = description_meta["content"] if description_meta else "未找到简介"

        # 查找所有的<a>标签
        links = soup.find_all('a')
        print("链接数量:", len(links))
        # 提取链接和对应的文字
        data_dict = {}
        for link in reversed(links):
            href = link.get('href')  # 获取链接
            text = link.get_text(strip=True)  # 获取文字内容
            if ".html" in href and suffix in href:  # 确保链接和文字都存在，并且链接包含后缀
                data_dict[f"{protocol}://{domain}{href}"] = text
            elif "list" in href and ".html" in href and printid:
                data_dict[f"{protocol}://{domain}{href}"] = text

        # 逆序存储
        data_dict = dict(reversed(data_dict.items()))

        output_dit["links"] = data_dict  # 将链接存储到字典中

        for i in output_dit["links"]:
            if "list" in i:
                print("目录内嵌，即将进行跳转")
                output_dit["links"] = extract_links_from_url(i, printid=0)["links"]  # 递归提取链接



        return output_dit  # 返回字典
    finally:
        # 关闭浏览器
        # driver.quit()
        pass


def create_unique_folder(base_folder="downloaded_html"):
    """
    创建唯一的文件夹，如果文件夹已存在，则创建新的文件夹
    :param base_folder: 基础文件夹名称
    :return: 创建的文件夹路径
    """
    folder = base_folder
    if os.path.exists(folder):
        # 添加时间戳以创建唯一文件夹
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        folder = f"{base_folder}_{timestamp}"
    os.makedirs(folder, exist_ok=True)
    return folder

def extract_main_content(url):
    driver = create_driver()
    try:
        # 打开目标网页
        driver.get(url)
        print("当前页面标题:", driver.title)

        # 获取页面 HTML 内容
        html_content = driver.page_source

        # 使用 BeautifulSoup 解析 HTML 内容
        soup = BeautifulSoup(html_content, 'html.parser')

        # 提取正文内容 <div class="Readarea"> 区块
        main_content = soup.find('div', class_='Readarea')  # 假设正文在 <div class="Readarea"> 中

        if main_content:
            # 查找并移除所有 <p class="readinline"> 标签
            for inline_tag in main_content.find_all('p', class_='readinline'):
                inline_tag.decompose()  # 从内容中移除该标签及其内容
        else:
            print("未找到 <div class='Readarea'> 区块")
        return main_content.get_text(separator='\n')
    finally:
        # 关闭浏览器
        driver.quit()

def extract_main_content_from_file(file_path):
    """
    从 HTML 文件中提取正文内容
    :param file_path: HTML 文件路径
    :return: 提取的正文内容
    """
    # 检测文件编码
    with open(file_path, "rb") as file:
        raw_data = file.read()
        detected_encoding = chardet.detect(raw_data)["encoding"]

    # 打开文件并读取内容
    with open(file_path, "r", encoding=detected_encoding) as file:
        html_content = file.read()

    # 使用 BeautifulSoup 解析 HTML 内容
    soup = BeautifulSoup(html_content, 'html.parser')

    # 提取正文内容 <div class="Readarea"> 区块
    main_content = soup.find('div', class_='Readarea')  # 假设正文在 <div class="Readarea"> 中

    if main_content:
        # 查找并移除所有 <p class="readinline"> 标签
        for inline_tag in main_content.find_all('p', class_='readinline'):
            inline_tag.decompose()  # 从内容中移除该标签及其内容

        # 返回正文内容，保留换行符
        return main_content.get_text(separator='\n')
    else:
        return "未找到 <div class='Readarea'> 区块"

# 使用aria2c下载文件
def ask_aria2c(links, output_file="aria2_tasks.txt", max_retries=3):
    """
    生成 aria2 下载任务文件，添加伪装浏览器的请求头，并返回链接与文件绝对路径的字典
    :param links: 链接列表
    :param output_file: 输出的任务文件名
    :param max_retries: 最大重试次数
    :return: 链接与文件绝对路径的字典
    """
    user_agent = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/113.0.0.0 Safari/537.36"
    headers = f"User-Agent: {user_agent}"

    # 写入任务文件
    with open(output_file, "w", encoding="utf-8") as file:
        for link in links:
            file.write(f"{link}\n")
            file.write(f"  header={headers}\n")  # 添加伪装浏览器的请求头
    print(f"aria2 任务文件已生成: {output_file}")

    # 创建唯一的下载文件夹
    download_folder = create_unique_folder("downloaded_html")
    print(f"下载文件将保存到: {download_folder}")

    # 自动调用 aria2c 下载
    print("正在调用 aria2c 下载文件...")
    subprocess.Popen(
        ["aria2c", "-i", output_file, "-d", download_folder, "--max-concurrent-downloads=12", "--quiet=true"],
        shell=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    # 构建链接与文件绝对路径的字典
    link_to_file = {}
    total_files = len(links)
    downloaded_files = set()

    # 使用 tqdm 显示进度条
    with tqdm(total=total_files, desc="下载进度", unit="file") as pbar:
        last_downloaded_count = 0
        no_update_duration = 0

        while len(downloaded_files) < total_files:
            current_files = set(os.listdir(download_folder))
            new_files = current_files - downloaded_files
            downloaded_files.update(new_files)

            # 更新进度条
            pbar.n = len(downloaded_files)
            pbar.refresh()

            # 检查是否有更新
            if len(downloaded_files) == last_downloaded_count:
                no_update_duration += 0.1
            else:
                no_update_duration = 0
                last_downloaded_count = len(downloaded_files)

            time.sleep(0.1)

            # 如果 1 秒内没有更新，终止循环
            if no_update_duration >= 3.0:
                pbar.close()
                print("1 秒内没有新文件下载，终止循环...")
                break

    # 输出缺少的文件地址
    missing_files = []
    for link in links:
        file_name = link.split("/")[-1]
        file_path = os.path.join(download_folder, file_name)
        if not os.path.exists(file_path):
            missing_files.append(link)

    if missing_files:
        print("以下文件未下载成功:")
        for missing_file in missing_files:
            print(missing_file)
    else:
        print("所有文件已成功下载！")

    # 重试下载缺失文件
    retries = 0
    while missing_files and retries < max_retries:
        print(f"正在重试下载缺失文件（第 {retries + 1} 次）...")
        with open(output_file, "w", encoding="utf-8") as file:
            for link in missing_files:
                file.write(f"{link}\n")
                file.write(f"  header={headers}\n")
        subprocess.Popen(
            ["aria2c", "-i", output_file, "-d", download_folder, "--max-concurrent-downloads=12", "--quiet=true"],
            shell=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        # 等待下载完成
        time.sleep(5)  # 等待 5 秒以便 aria2c 下载

        # 检查缺失文件
        missing_files = [
            link for link in missing_files
            if not os.path.exists(os.path.join(download_folder, link.split("/")[-1]))
        ]
        retries += 1

    if missing_files:
        print("以下文件在重试后仍未下载成功:")
        for missing_file in missing_files:
            print(missing_file)
    else:
        print("所有缺失文件已成功下载！")

    # 构建链接与文件路径的映射
    for link in links:
        file_name = link.split("/")[-1]
        file_path = os.path.abspath(os.path.join(download_folder, file_name))
        if os.path.exists(file_path):
            link_to_file[link] = file_path

    return link_to_file

# 示例调用
if __name__ == "__main__":
    # 获取链接
    # url = "https://www.tab2.cc/kan/83646/"
    # url = "https://0a6ca3388eefac0c.bie5.cc/html/45336/"
    url = "https://0a6ca3388eefac0c.bie5.cc/html/45446"
    result = extract_links_from_url(url)
    print("小说标题", result["book_name"])
    print("小说简介", result["description"])

    links_dict = result["links"]  # 获取所有链接
    # 提取正文内容
    links = list(links_dict.keys())  # 获取所有链接
    print("链接数量:", len(links))
    # 调用函数并获取链接与文件绝对路径的字典
    file_dict = ask_aria2c(links)

    # 确保输出文件夹存在
    output_folder = "output"
    os.makedirs(output_folder, exist_ok=True)

    # 添加进度条
    with open(rf"output/{result["book_name"]}.txt", "w", encoding="utf-8") as file:
        # 先写入标题和简介
        file.write(f"小说标题: {result['book_name']}\n")
        file.write(f"小说简介: {result['description']}\n")
        file.write("=" * 50 + "\n\n")  # 分隔符
        
        # 使用 tqdm 显示进度条
        with tqdm(total=len(file_dict), desc="处理进度", unit="file") as pbar:
            for link, file_path in file_dict.items():
                content = extract_main_content_from_file(file_path)
                
                # 写入到文件
                file.write(f"{links_dict[link]}\n")
                file.write(f"\n{content}\n\n")
                file.write("=" * 50 + "\n\n")  # 分隔符
                
                # 更新进度条
                pbar.update(1)














# 多线程处理链接
def process_links(links):
    def fetch_content(link):
        print(f"正在处理链接: {link}")
        content = extract_main_content(link)
        return link, content

    with ThreadPoolExecutor(max_workers=12) as executor:  # 设置线程池最大线程数
        results = list(executor.map(fetch_content, links))
    return results

# # 示例调用
# if __name__ == "__main__":
#     # 获取链接
#     url = "https://www.tab2.cc/kan/222095/"
#     result = extract_links_from_url(url)

#     # 提取正文内容
#     links = list(result.keys())  # 获取所有链接
#     contents = process_links(links)

#     # 打印结果并写入到 txt 文件
#     with open("output.txt", "w", encoding="utf-8") as file:
#         for link, content in contents:
#             # 写入到文件
#             file.write(f"{result[link]}\n")
#             file.write(f"\n{content}\n\n")
#             file.write("=" * 50 + "\n")  # 分隔符