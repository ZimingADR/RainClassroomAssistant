import hashlib
import os
import re
import threading
import time

import PyPDF2
import requests
from fpdf import FPDF
from PIL import Image, ImageDraw, ImageFont


class PPTManager:
    threading_count = 8
    title_dict = {}

    def __init__(self, data, lessonname, downloadpath="downloads"):
        self.lessonname = self.validateTitle(lessonname)
        self.title = self.validateTitle(data["title"]).strip()
        self.title_dict[self.title] = 1
        self.timestamp = str(time.time())
        self.timeinfo = time.strftime(
            "%Y%m%d-%H%M%S", time.localtime(float(self.timestamp))
        )
        self.downloadpath = downloadpath

        self.lessondownloadpath = os.path.join(downloadpath, self.lessonname)

        self.cachedirpath = os.path.join(downloadpath, "rainclasscache")
        self.lessonpath = os.path.join(self.cachedirpath, self.lessonname)
        self.titlepath = os.path.join(self.lessonpath, self.title)
        self.imgpath = os.path.join(self.titlepath, self.timestamp)

        self.slides = data["slides"]
        self.width = data["width"]
        self.height = data["height"]
        self.md5_list = []
        self.check_dir()

    def validateTitle(self, title):
        # 首先移除所有不可打印字符（除了常见的空格、换行等）
        title = "".join(
            char for char in title if char.isprintable() or char in ["\t", "\n", "\r"]
        )

        # 替换Windows不允许的文件名字符
        rstr = r"[\/\\\:\*\?\"\<\>\|]"  # '/ \ : * ? " < > |'
        new_title = re.sub(rstr, "_", title)  # 替换为下划线

        # 移除多余的空格和下划线
        new_title = re.sub(r"[_\s]+", "_", new_title)  # 多个空格或下划线替换为一个
        new_title = new_title.strip("_")  # 移除开头和结尾的下划线

        return new_title

    def check_dir(self):
        if not os.path.exists(self.downloadpath):
            os.mkdir(self.downloadpath)

        if not os.path.exists(self.lessondownloadpath):
            os.mkdir(self.lessondownloadpath)

        if not os.path.exists(self.cachedirpath):
            os.mkdir(self.cachedirpath)
        if not os.path.exists(self.lessonpath):
            os.mkdir(self.lessonpath)
        if not os.path.exists(self.titlepath):
            os.mkdir(self.titlepath)
        if not os.path.exists(self.imgpath):
            os.mkdir(self.imgpath)

    def download(self):
        download_thread = []
        div_num = int(len(self.slides) / self.threading_count)
        if div_num < 1:
            div_num = 1
        for i in range(0, len(self.slides), div_num):
            slides = self.slides[i : min(i + div_num, len(self.slides))]
            download_thread.append(self.DownloadThread(slides, self.imgpath))
        for thread in download_thread:
            thread.start()
        for thread in download_thread:
            thread.join()

    def get_problems(self):
        slides = [problem for problem in self.slides if "problem" in problem.keys()]
        index = [problem["index"] for problem in slides]
        problems = [problem["problem"] for problem in slides]
        for i in range(len(problems)):
            problems[i]["index"] = index[i]
        return problems

    def get_md5(self, file):
        with open(file, "rb") as f:
            md5 = hashlib.md5(f.read()).hexdigest()
        return md5

    def get_sha256(self, file):
        with open(file, "rb") as f:
            sha256 = hashlib.sha256(f.read()).hexdigest()
        return sha256

    def add_hash(self, path):
        for img in os.listdir(path):
            self.hash_list.add(self.get_md5(os.path.join(path, img)))
            print(os.path.join(path, img))

    def generate_ppt(self):
        import gc

        from reportlab.lib.utils import ImageReader
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont
        from reportlab.pdfgen import canvas

        pdf_name = self.title + ".pdf"

        # Keep original cache for web UI, so we DO NOT delete the images
        # We output to lessondownloadpath
        final_pdf_path = os.path.join(self.lessondownloadpath, pdf_name)
        if os.path.exists(final_pdf_path):
            pdf_name = self.title + "_" + str(self.timeinfo) + ".pdf"
            final_pdf_path = os.path.join(self.lessondownloadpath, pdf_name)

        c = canvas.Canvas(final_pdf_path, pagesize=(self.width, self.height))
        c.setAuthor("RainClassroom Headless Assistant")

        # Acquire global OCR lock before loading PaddleOCR to prevent OOM
        from Scripts.Utils import ocr_lock

        ocr_lock.acquire()

        try:
            # Lazy load OCR engine
            from paddleocr import PaddleOCR

            ocr = PaddleOCR(
                use_angle_cls=True, lang="ch", use_gpu=False, show_log=False
            )
        except Exception as e:
            ocr_lock.release()
            raise e

        try:
            # Look for a default Chinese font
            font_path = "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc"
            if not os.path.exists(font_path):
                # fallback for typical linux GUI if present
                font_path = "/usr/share/fonts/truetype/arphic/ukai.ttc"
            if os.path.exists(font_path):
                pdfmetrics.registerFont(TTFont("CH", font_path))
                font_name = "CH"
            else:
                font_name = None  # Set to None to indicate missing font
        except Exception:
            font_name = None

        try:
            for slide in self.slides:
                image_name = os.path.join(self.imgpath, str(slide["index"]) + ".jpg")
                if not os.path.exists(image_name):
                    continue

                # Draw the image on the PDF canvas
                c.drawImage(
                    ImageReader(image_name), 0, 0, width=self.width, height=self.height
                )

                # Extract OCR to create searchable text layer
                result = ocr.ocr(image_name, cls=True)
                if result and result[0] and font_name:
                    for line in result[0]:
                        box = line[0]
                        text = line[1][0]

                        # Compute bounding box
                        x0 = min([p[0] for p in box])
                        y0 = min([p[1] for p in box])
                        x1 = max([p[0] for p in box])
                        y1 = max([p[1] for p in box])

                        box_width = x1 - x0
                        box_height = y1 - y0

                        # reportlab y is bottom-up, paddleocr y is top-down
                        pdf_y = self.height - y1

                        c.saveState()
                        # Make text transparent
                        c.setFillAlpha(0)

                        # Scale text font size roughly based on box height
                        c.setFont(font_name, box_height)

                        # Draw text over the image
                        c.drawString(x0, pdf_y, text)
                        c.restoreState()

                c.showPage()  # End slide

            c.save()

        finally:
            # Always ensure lock and memory are released!
            del ocr
            gc.collect()
            ocr_lock.release()

        return pdf_name

    def delete_cache(self):
        # We DO NOT delete cache anymore because the Web UI needs the images.
        pass

    def start(self):
        if self.title_dict.get(self.title) is None:
            return None, None
        self.download()
        pdfname = self.generate_ppt()
        self.delete_cache()
        usetime = round(time.time() - float(self.timestamp), 4)
        self.title_dict.pop(self.title, None)
        return pdfname, usetime

    def __eq__(self, __value: object) -> bool:
        if self.title != __value.title:
            return False
        else:
            return self.slides == __value.slides

    class DownloadThread(threading.Thread):
        def __init__(self, slides, cacheimgpath):
            threading.Thread.__init__(self)
            self.slides = slides
            self.imgpath = cacheimgpath

        def download(self, slide):
            url = slide["cover"]
            if url == "":
                return
            index = slide["index"]
            image_name = os.path.join(self.imgpath, str(index) + ".jpg")
            with open(image_name, "wb") as f:
                f.write(requests.get(url).content)

        def run(self):
            for slide in self.slides:
                self.download(slide)


if __name__ == "__main__":
    data = {
        "title": "第一章",
        "slides": [
            {
                "index": 1,
                "cover": "https://rainclass.oss-cn-shanghai.aliyuncs.com/cover/2021/09/17/1631861003.jpg",
                "problem": {"answers": [1, 2, 3, 4]},
            },
            {
                "index": 2,
                "cover": "https://rainclass.oss-cn-shanghai.aliyuncs.com/cover/2021/09/17/1631861003.jpg",
                "problem": {"answers": [1, 2, 3, 4]},
            },
        ],
        "width": 1920,
        "height": 1080,
    }

    def get_time(function):
        start_time = time.time()
        for image in os.listdir(ppt.cachepath):
            function(ppt.cachepath + "\\" + image)
        end_time = time.time()
        print(function.__name__)
        print(
            f"{end_time - start_time}/{len(os.listdir(ppt.cachepath))}={(end_time - start_time)/len(os.listdir(ppt.cachepath))}"
        )
        print("----------------------------------------------------------------")

    downloadpath = "downloads"
    ppt = PPTManager(data, downloadpath)
    get_time(ppt.get_md5)
    get_time(ppt.get_sha256)
    ppt.start()
