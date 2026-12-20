from runtime import BASE, CHROMIUM
from playwright.sync_api import sync_playwright
from PIL import Image

output = str(BASE/"output/test.png")

with sync_playwright() as p:
    browser = p.chromium.launch(
        executable_path=CHROMIUM,
        headless=True,
        args=["--disable-dev-shm-usage"]
    )

    page = browser.new_page(
        viewport={"width": 1440, "height": 2560},
        device_scale_factor=1
    )

    page.set_content("""
        <html>
        <body style="background:white;
                     font-family:sans-serif;
                     padding:60px;">
          <h1 style="font-size:100px;">PaperHome</h1>
          <p style="font-size:48px;">
            Rendering engine operational.
          </p>
          <div style="display:flex;height:240px;">
            <div style="flex:1;background:black;"></div>
            <div style="flex:1;background:red;"></div>
            <div style="flex:1;background:green;"></div>
            <div style="flex:1;background:blue;"></div>
            <div style="flex:1;background:yellow;"></div>
          </div>
        </body>
        </html>
    """)

    page.screenshot(path=output)
    browser.close()

with Image.open(output) as img:
    print("Image resolution:", img.size)

print("Rendering successful:", output)
