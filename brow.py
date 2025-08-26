from patchright.sync_api import sync_playwright
from helpers import find_closest_color
from PIL import Image
from io import BytesIO
from tqdm import tqdm
import json
import traceback
import shutil
import random
import time
import cloudscraper
import math
import re

ANTIBAN = False

class MainClass():
    def __init__(self):
        imported_config = json.load(open("config.json", "r", encoding="utf-8"))

        self.fake_payload = None
        self.jcookies = json.load(open(imported_config["jcookies"], "r", encoding="utf-8"))
        self.extra_url = imported_config["extra_url"]
        self.target_area = imported_config["target_area"]
        self.image_path = imported_config["image_path"]
        self.browser_config = imported_config["browser_config"]

        self.accounts = {}
        self.browser_proxy = None
        self.skip_account_check = True
        self.hijacked_payload = {
            "colors": [],
            "coords": [],
            "cookie": None
        }
        self.last_ammount_painted = None

    def fake_place(self, route, request):
        scraper = cloudscraper.create_scraper()
        print("[FakePlace] Intercepting Request")
        if request.method != "POST":
            print("[FakePlace] Request was not POST")
            return route.continue_()
        print("[FakePlace] Request is effectively POST")

        data = request.post_data or ""
        try:
            original = json.loads(data)

            request_payload = {
                "colors": self.hijacked_payload["colors"],
                "coords": self.hijacked_payload["coords"],
                "t": original.get("t")
            }

            payload_json_string = json.dumps(request_payload)

            headers = {
                'sec-ch-ua-platform': '"Windows"',
                'Referer': 'https://wplace.live/',
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/139.0.0.0 Safari/537.36',
                'sec-ch-ua': '"Not;A=Brand";v="99", "Google Chrome";v="139", "Chromium";v="139"',
                'Content-Type': 'text/plain;charset=UTF-8',
                'sec-ch-ua-mobile': '?0',
            }

            print(f"[FakePlace] Sending Hijacked Request with headers: {headers}; data: {payload_json_string}, and cookie: {self.hijacked_payload["cookie"]}")
            hijacked_response = scraper.post(
                url=request.url,
                cookies={
                    'j': self.hijacked_payload["cookie"]
                },
                headers=headers,
                data=payload_json_string,
                proxies=self.browser_proxy
            )
            print(f"[FakePlace] Hijacked Response: {hijacked_response.text}")
            hijacked_response.raise_for_status()
            self.last_ammount_painted = hijacked_response.json()["painted"]
        except Exception as e:
            key_to_delete = None
            for key, subdict in self.accounts.items():
                if subdict.get("cookie", {}).get("value") == self.hijacked_payload["cookie"]:
                    key_to_delete = key
                    break
            if key_to_delete:
                print(f"[FakePlace] Removing account {key_to_delete} due to error: {e}")
                del self.accounts[key_to_delete]
                if hijacked_response.status_code == 451:
                    print(f"[WARNING] ATTENTION - ACCOUNT WITH NAME {key_to_delete} HAS BEEN BANNED! - PROCESS HAS BEEN KILLED FOR SAFETY.")
                    exit()
            else:
                print(f"[FakePlace] Error occurred for an unidentifiable account: {e}")
            raise e 
        finally:
            print(f"[FakePlace] Fullfilling route")
            route.fulfill(
                status=200,
                content_type="application/javascript",
                body=json.dumps({"painted": 1})
            )
    
    def check_cf(self, page):
        cf_widget = page.locator("[id^='cf-chl-widget-'][id$='_response']")
        try:
            cf_widget.wait_for(state="attached", timeout=1000)
        except Exception as e:
            print("[CheckCaptcha] Captcha was detected but not attached")
            return
        start_time = time.time()
        handled = False

        while (time.time() - start_time) < 10 and handled is False:
            if cf_widget.input_value().strip().startswith("0."):
                print(f"[CheckCaptcha] Captcha was autocompleted - Took {round(time.time() - start_time, 2)}s")
                handled = True
                return
            
        if handled is False:
            print("[CheckCaptcha] Attempting to solve Captcha")
            page.mouse.click(519, 676, delay=random.randint(20, 80))
            page.wait_for_timeout(5000)
    
    def generate_tasks(self) -> list:
        print("[TaskGenerator] Opening input image")
        scraper = cloudscraper.create_scraper()
        img = Image.open(self.image_path).convert("RGBA")
        img_pixels = img.load()
        img_width, img_height = img.size

        if (1024 - self.target_area["init_x"]) < img_width:
            raise ValueError("Image is larger than available area, on axis X")
        if (1024 - self.target_area["init_y"]) < img_height:
            raise ValueError("Image is larger than available area, on axis Y")
        
        print("[TaskGenerator] Requesting live map")
        chunk_url = f'https://backend.wplace.live/files/s0/tiles/{self.target_area["chunk_x"]}/{self.target_area["chunk_y"]}.png'
        response = scraper.get(chunk_url, proxies=None)
        response.raise_for_status()
        chunk_map = Image.open(BytesIO(response.content)).convert("RGBA")
        crop_box = (
            self.target_area["init_x"],
            self.target_area["init_y"],
            self.target_area["init_x"] + img_width,
            self.target_area["init_y"] + img_height
        )
        chunk_area = chunk_map.crop(crop_box)
        chunk_area.save("tmp.png")
        chunk_pixels = chunk_area.load()

        print("[TaskGenerator] Comparing pixels")
        tasks = list()
        correct_pixels = 0
        incorrect_pixels = 0
        for y in range(img_height):
            for x in range(img_width):
                current_pixels = chunk_pixels[x, y]
                target_pixels = img_pixels[x, y]
                if target_pixels == (0, 0, 0, 0):
                    continue

                target_id, target_name = find_closest_color(target_pixels)
                current_id, _ = find_closest_color(current_pixels)

                if current_id != target_id:
                    tasks.append({
                        "coord": [self.target_area["init_x"] + x, self.target_area["init_y"] + y],
                        "color_id": target_id,
                        "color_name": target_name
                    })
                    incorrect_pixels += 1
                else:
                    correct_pixels += 1
        
        print(f"[TaskGenerator] Finished processing. Incorrect Pixels: {incorrect_pixels}; Correct Pixels: {correct_pixels}")

        return tasks
    
    def get_user_info(self, j: str):
        scraper = cloudscraper.create_scraper()
        cookies = {
            'j': j,
        }
        headers = {
            'sec-ch-ua-platform': '"Windows"',
            'Referer': 'https://wplace.live/',
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/139.0.0.0 Safari/537.36',
            'sec-ch-ua': '"Not;A=Brand";v="99", "Google Chrome";v="139", "Chromium";v="139"',
            'sec-ch-ua-mobile': '?0',
        }
        return scraper.get('https://backend.wplace.live/me', headers=headers, cookies=cookies, proxies=None)

    def get_account(self):
        nearest_name, nearest_data = None, None
        nearest_time = float("inf")

        for name, data in self.accounts.items():
            if data["available_at"] < time.time():
                return data, name
            if data["available_at"] < nearest_time:
                nearest_time = data["available_at"]
                nearest_name, nearest_data = name, data

        if nearest_data:
            wait_time = nearest_time - time.time()
            print(f"[GetAccount] No accounts available. Nearest available: {nearest_name} in {wait_time:.2f}s")
        return None, None

    def run(self):
        with sync_playwright() as p:
            slave_jcookie = None
            proxy = None

            print(f"[Preparations] Verifying accounts")
            pb = tqdm(total=len(self.jcookies))
            account_index = 0
            total_accounts = 0
            for email, cookie_dict in self.jcookies.items():
                try:
                    try:
                        if self.skip_account_check is not True:
                            resp = self.get_user_info(cookie_dict['value'])
                            resp.raise_for_status()
                    except Exception as e:
                        print(f"[Preparations] Skipping account {email} because get_user_info raised an exception - Response contents: {resp.text}")
                        continue

                    if slave_jcookie is None:
                        print(f"[Preparations] Using {email} as slave account")
                        slave_jcookie = cookie_dict
                    else:
                        self.accounts[email] = {
                            "cookie": cookie_dict,
                            "available_at": 0,
                            "index": account_index
                        }
                        total_accounts += 1
                finally:
                    pb.update()
            del pb

            print(f"[Preparations] Available Accounts: {len(self.accounts)}")

            shutil.rmtree(self.browser_config["user_data_dir"], ignore_errors=True)
            ctx = p.chromium.launch_persistent_context(
                user_data_dir=self.browser_config["user_data_dir"],
                channel=self.browser_config["channel"],
                executable_path=self.browser_config["executable_path"],
                headless=False,
                no_viewport=True,
                viewport={"width": 1280, "height": 720},
                proxy=proxy
            )
            self.browser_proxy = proxy
            ctx.add_cookies([slave_jcookie])

            page = ctx.new_page()
            page.route("https://backend.wplace.live/s0/pixel/*/*", self.fake_place)
            page.goto(f"https://wplace.live{self.extra_url}", wait_until="networkidle")
            if "Your estimated wait time is" in page.content():
                print("[Preparations] Detected CF Queue")
                match = re.search(r"(\d+)\s*minute", page.content(), re.IGNORECASE)
                if match:
                    minutes = int(match.group(1))
                else:
                    minutes = 2
                print(f"[Preparations] Wait time: {minutes} minutes")
                page.wait_for_timeout(60*1000*minutes)
            page.wait_for_timeout(10*1000)
            page.keyboard.press('Escape', delay=random.randint(20, 80))
            page.keyboard.press('Escape', delay=random.randint(20, 80))
            page.keyboard.press('Escape', delay=random.randint(20, 80))

            while True:
                try:
                    print("[MainLoop] Generating Tasks")
                    tasks = self.generate_tasks()
                    progress_pb = tqdm(total=len(tasks))
                    while len(tasks) > 1:
                        tjaccount, tjname = None, None
                        try:
                            tjaccount, tjname = self.get_account()
                            if tjaccount is None:
                                page.wait_for_timeout(1000)
                                continue
                            tjcookie = tjaccount["cookie"]["value"]

                            try:
                                tjresp = self.get_user_info(tjcookie)
                                tjresp.raise_for_status()
                                tjdata = tjresp.json()
                            except Exception as e:
                                print(f"[MainLoop] Error while obtaining user info for {tjname}; Removing from list.")
                                del self.accounts[tjname]
                                continue

                            print(f"[MainLoop] User {tjname} with cookie {tjcookie} returned successfully: {tjdata}")
                            
                            tjcharges = math.floor(tjdata["charges"]["count"])
                            if tjcharges < 1:
                                available_in = (tjdata["charges"]["cooldownMs"]/1000)*(0.5*total_accounts)
                                self.accounts[tjname]["available_at"] = time.time() + available_in
                                print(f"[MainLoop] User {tjname} had 0 charges. Setting it's timer to the max.")

                            self.hijacked_payload = {
                                "colors": [],
                                "coords": [],
                                "cookie": tjcookie
                            }

                            for x in range(1, tjcharges):
                                try:
                                    resp = tasks.pop(0)
                                    self.hijacked_payload["colors"].append(resp["color_id"])
                                    self.hijacked_payload["coords"].extend(resp["coord"])
                                except IndexError:
                                    pass

                            print("[MainLoop] Clicking Center")
                            page.mouse.click(page.viewport_size['width']/2, page.viewport_size['height']/2, delay=random.randint(20, 80))
                            page.wait_for_timeout(400)
                            self.check_cf(page)

                            print("[MainLoop] Clicking Pre-Paint Button")
                            page.click("body > div:nth-child(1) > div.disable-pinch-zoom.relative.h-full.overflow-hidden.svelte-6wmtgk > div.absolute.bottom-0.left-0.z-50.w-full.sm\:left-1\/2.sm\:max-w-md.sm\:-translate-x-1\/2.md\:max-w-lg > div > div > div.hide-scrollbar.flex.max-w-full.gap-1\.5.overflow-x-auto.px-3.pb-2.pt-3.sm\:pb-3 > button:nth-child(1)", delay=random.randint(20, 80))
                            page.wait_for_timeout(400)
                            self.check_cf(page)
                            
                            if self.last_ammount_painted is not None:
                                progress_pb.update(self.last_ammount_painted)
                                self.last_ammount_painted = None
                            print("[MainLoop] Clicking Paint Button")
                            page.click("body > div:nth-child(1) > div.disable-pinch-zoom.relative.h-full.overflow-hidden.svelte-6wmtgk > div.absolute.bottom-0.left-0.z-50.w-full > div > div > div.relative.h-12.sm\:h-14 > div.absolute.bottom-0.left-1\/2.-translate-x-1\/2 > button", delay=random.randint(20, 80))
                            page.wait_for_timeout(400)
                            self.check_cf(page)

                            print("[MainLoop] Sleeping for 5 seconds")
                            page.wait_for_timeout(400)
                        except Exception as e:
                            print(f"[MainLoop] Got Exception: {''.join(str(item) for item in traceback.format_exception(type(e), e, e.__traceback__))}")
                            print(f"[MainLoop] Reloading Tab")
                            page.reload(wait_until="networkidle")

                            temp_page = ctx.new_page()
                            temp_resp = temp_page.goto("https://backend.wplace.live/me")

                            if temp_resp.status != 200:
                                Exception(f"Reload Account Check Failed Status: {temp_resp.status}")

                            temp_json = temp_resp.json()
                            if "charges" not in temp_json:
                                Exception(f"Reload Account Check Failed Json: {temp_json}")

                            temp_page.close()
                            print("[MainLoop] Successfull Reload Check")
                        finally:
                            page.keyboard.press('Escape', delay=random.randint(20, 80))
                            page.keyboard.press('Escape', delay=random.randint(20, 80))
                            page.keyboard.press('Escape', delay=random.randint(20, 80))

                            if tjname in self.accounts:
                                available_in = (tjdata["charges"]["cooldownMs"]/1000)*(0.5*total_accounts)
                                self.accounts[tjname]["available_at"] = time.time() + available_in
                except Exception as e:
                    print(f"[MainLoop] Got Exception: {''.join(str(item) for item in traceback.format_exception(type(e), e, e.__traceback__))}")
                    print("[MainLoop] Changing Slave Account")
                    ns_name = None
                    while ns_name is None:
                        ns_account, ns_name = self.get_account()
                        time.sleep(1000)

                    slave_jcookie = ns_account['cookie']
                    del self.accounts[ns_name]
                    

if __name__ == "__main__":
    obj = MainClass()
    obj.run()