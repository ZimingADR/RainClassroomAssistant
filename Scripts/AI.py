import gc
import json
import logging
import os
import re

from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)


from Scripts.Utils import ocr_lock


class AISolver:
    def __init__(self):
        # We don't initialize the models here to save RAM
        self.api_key = os.getenv("LLM_API_KEY")
        self.api_base = os.getenv("LLM_API_BASE", "https://api.openai.com/v1")
        self.model_name = os.getenv("LLM_MODEL_NAME", "gpt-3.5-turbo")
        self.prompt_template = os.getenv(
            "LLM_PROMPT",
            'Extract the question and choices from the text. Return only the correct answer(s) as a JSON list. Example: ["A", "C"] or [1]. Context: {text}',
        )

    def _get_ocr_text(self, image_path):
        """
        Lazy loads PaddleOCR to extract text, then deletes the instance to free memory.
        Enforces use_gpu=False and lightweight models.
        """
        # Lazy import
        from paddleocr import PaddleOCR

        logger.info(f"Initializing PaddleOCR for {image_path}")
        # Initialize lightweight OCR (Mobile version)
        ocr = PaddleOCR(use_angle_cls=True, lang="ch", use_gpu=False, show_log=False)

        result = ocr.ocr(image_path, cls=True)
        text_lines = []
        if result and result[0]:
            for line in result[0]:
                text_lines.append(line[1][0])

        ocr_text = "\n".join(text_lines)

        # Free memory! Very important for 2GB RAM instances.
        del ocr
        gc.collect()

        return ocr_text

    def _call_llm(self, ocr_text):
        """
        Lazy loads OpenAI client, calls API, parses response.
        """
        if not self.api_key:
            return "Error: LLM_API_KEY not set in .env"

        from openai import OpenAI

        client = OpenAI(api_key=self.api_key, base_url=self.api_base)

        prompt = self.prompt_template.format(text=ocr_text)

        try:
            logger.info(f"Calling LLM {self.model_name}")
            response = client.chat.completions.create(
                model=self.model_name,
                messages=[
                    {
                        "role": "system",
                        "content": "You are a smart assistant that solves multiple choice and fill-in-the-blank questions from OCR text. Always return the answer strictly as a JSON array of strings or integers.",
                    },
                    {"role": "user", "content": prompt},
                ],
                temperature=0.1,
            )
            raw_answer = response.choices[0].message.content
            logger.info(f"LLM Raw Answer: {raw_answer}")

            # Attempt to parse JSON array out of the response (e.g., if it says "```json [1, 2] ```")
            match = re.search(r"\[.*\]", raw_answer, re.DOTALL)
            if match:
                try:
                    parsed = json.loads(match.group(0))
                    # Basic validation
                    if isinstance(parsed, list):
                        return parsed
                except json.JSONDecodeError:
                    pass
            return raw_answer  # Fallback

        except Exception as e:
            logger.error(f"LLM Error: {e}")
            return f"Error connecting to LLM: {str(e)}"
        finally:
            del client
            gc.collect()

    def solve(self, image_path):
        """
        Runs the full pipeline synchronously with a thread lock to prevent OOM.
        """
        if not ocr_lock.acquire(blocking=False):
            return {
                "error": "Another AI task is currently running. Please try again later.",
                "ocr_text": "",
            }

        try:
            logger.info(f"Starting solve pipeline for {image_path}")
            ocr_text = self._get_ocr_text(image_path)
            if not ocr_text.strip():
                return {"error": "No text detected by OCR", "ocr_text": ""}

            answer = self._call_llm(ocr_text)

            return {"ocr_text": ocr_text, "answer": answer}
        except Exception as e:
            logger.error(f"Pipeline error: {e}")
            return {"error": str(e), "ocr_text": ""}
        finally:
            ocr_lock.release()
