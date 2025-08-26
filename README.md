# WNuke
Software to automatically paint stuff on Wplace. Tested with over 230 accounts for 3 days with no crashes. Mostly undetected, only banned when painting rule-infringing stuff.

# How to use
Dependencies:
- cloudscraper
- patchright with chrome installed
- tqdm
- pillow
- shutil

To use this software you need:
- Experience with playwright
- A list of j-cookies at hand. (A j-cookie is what wplace uses for identification)
- A host capable of running a headful browser. (Made for windows)

You can find examples on the repository.

Open the `config.json` file and edit the following entries:
- `jcookies`: path to a json file containing all the j-cookies for your slave accounts.
- `extra_url`: arguments after the domain name of the share url pointing to a pixel in the middle of the chunk.
- `target_area`: dict containing arguments for painting where: `chunk_x` for X chunk coordinate, `chunk_y` for Y chunk coordinate, `init_x` for starting x coordinate (inside chunk), `init_y` for starting y coordinate (inside chunk)
- `image_path`: path pointing to the image to be printed
- `browser_config`: config to be used for initating the browser. `user_data_dir` for path where the user data is going to be stored (only one per session), `channel` for browser type to use, `executable_path` for path to the browser executable.

Afterwards, execute main.py, and leave it there. The terminal should show a progress bar showing the progress for missing incorrect pixels.

For optimization, you can use fully transparent pixels to "skip" pixels on the wplace canvas.

# Support
If you find a problem, open an issue with the traceback log alongside the used configuration, including the coordinates you used.

This software is only provided as a proof-of-concept. 
Do not expect to be assisted in any way or form.
Software may be archived any time.