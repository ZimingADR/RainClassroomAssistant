import json
import logging
import os
import threading
import traceback
from collections import deque

import requests
from deepdiff import DeepDiff

from Scripts.Utils import (
    get_config_dir,
    get_config_path,
    get_initial_data,
    get_user_info,
)


class HeadlessUI:
    def __init__(self):
        self.config = self.load_config()
        self.is_active = False
        self.monitor_t = None
        self.logs = deque(maxlen=100)  # Keep last 100 logs in memory for the web UI
        self.courses = []

        # Configure logging
        os.makedirs("logs", exist_ok=True)
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s [%(levelname)s] %(message)s",
            handlers=[
                logging.FileHandler("logs/rainclassroom.log"),
                logging.StreamHandler(),
            ],
        )
        self.logger = logging.getLogger(__name__)

        # Dummy signal replacer
        class SignalReplacer:
            def __init__(self, ui, signal_type):
                self.ui = ui
                self.signal_type = signal_type

            def emit(self, *args, **kwargs):
                if self.signal_type == "message":
                    self.ui.add_message(args[0], type=args[1] if len(args) > 1 else 0)
                elif self.signal_type == "add_course":
                    self.ui.add_course(args[0], args[1] if len(args) > 1 else -1)
                elif self.signal_type == "del_course":
                    self.ui.del_course(args[0])

        self.add_message_signal = SignalReplacer(self, "message")
        self.add_course_signal = SignalReplacer(self, "add_course")
        self.del_course_signal = SignalReplacer(self, "del_course")

    def load_config(self):
        dir_route = get_config_dir()
        config_route = get_config_path()
        if not os.path.exists(dir_route):
            os.makedirs(dir_route)

        if not os.path.exists(config_route):
            initial_data = get_initial_data()
            with open(config_route, "w+") as f:
                json.dump(initial_data, f, indent=4)
            return initial_data

        try:
            with open(config_route, "r") as f:
                data = json.load(f)
                info = DeepDiff(get_initial_data(), data)
                # Just return data even if diff is found, to prevent crash, unless keys are missing
                return data
        except Exception as e:
            old_config = None
            try:
                with open(config_route, "r") as f:
                    old_config = json.load(f)
            except:
                pass
            with open(config_route, "w+") as f:
                initial_data = get_initial_data(old_config)
                json.dump(initial_data, f, indent=4)
                return initial_data

    def check_login(self):
        if not self.config.get("sessionid"):
            return False, {}
        code, user_info = get_user_info(self.config["sessionid"], self.config["region"])
        if code == 50000:
            return False, user_info
        elif code == 0:
            return True, user_info
        return False, user_info

    def add_message(self, message, type=0):
        self.logger.info(message)
        self.logs.append({"message": message, "type": type})

    def notify_apprise(self, event, message, title="RainClassroom Notification"):
        # Could implement basic Apprise call here if needed
        # To avoid overhead, logging it for now
        self.logger.info(f"Notification: {title} - {message}")

    def add_course(self, course_data, index):
        for course in self.courses:
            if course == course_data:
                return
        self.courses.append(course_data)

    def del_course(self, index):
        # We don't really delete courses in headless mode, just log
        pass

    def active(self):
        from Scripts.Monitor import monitor

        if not self.is_active:
            self.monitor_t = threading.Thread(target=monitor, args=(self,), daemon=True)
            self.is_active = True
            self.monitor_t.start()
            self.add_message("Monitor started", 0)

    def deactive(self):
        self.is_active = False
        if self.monitor_t:
            self.monitor_t.join(timeout=2.0)
        self.add_message("Monitor stopped", 0)
