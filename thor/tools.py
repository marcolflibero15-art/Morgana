import os
import pyautogui


class Tools:

    def open_app(self, path: str):

        print(f"[THOR] opening app: {path}")
        os.startfile(path)

    def write_text(self, text: str):

        print(f"[THOR] typing: {text}")
        pyautogui.write(text)

    def press_key(self, key: str):

        print(f"[THOR] pressing: {key}")
        pyautogui.press(key)