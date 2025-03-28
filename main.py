from fastapi import FastAPI, WebSocket, WebSocketDisconnect
import cv2
import numpy as np
from pylibdmtx.pylibdmtx import decode  # Import decode from pylibdmtx
from concurrent.futures import ProcessPoolExecutor
import pandas as pd
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler
import asyncio
import time
from contextlib import asynccontextmanager
from PIL import Image

# THIS FOLDER PATH NEEDS TO BE EDITED FOR THE USERS PATH
folder_path = "/Users/austenbloembergen/Documents/OpticBook 4800_Scanner"  # The folder to monitor
websocket_clients = []  # List to track WebSocket clients

async def send_to_clients(box_code=None, qr_codes=None, processing=False):
    """Send processed data to all connected WebSocket clients."""
    for client in websocket_clients:
        await client.send_json({
            "box_code": box_code,
            "qr_codes": qr_codes,
            "processing": processing
        })

# File System Event Handler
class FileHandler(FileSystemEventHandler):
    """Handles new file uploads in the monitored folder."""

    def on_created(self, event):
        """Triggered when a new file is added to the monitored folder."""
        if not event.is_directory:
            filepath = event.src_path
            print(f"New file found: {filepath}")

            # Create a new event loop for the background thread
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)  # Set this new event loop for this thread

            # Notify clients that a file is found and being processed
            loop.create_task(send_to_clients(processing=True))
            loop.run_until_complete(asyncio.gather(*asyncio.all_tasks(loop)))

            # wait to open while scanner finishes uploading file to folder
            time.sleep(6)

            # Read the file content for processing
            with open(filepath, "rb") as f:
                file_bytes = f.read()

            # Process the image and get the result
            box_code, qr_codes = process_image(file_bytes)
            
            print(f"Processed data: Box Code: {box_code}, QR Codes: {qr_codes}")

            # Send processed data to all connected WebSocket clients
            loop.create_task(send_to_clients(box_code=box_code, qr_codes=qr_codes, processing=False))
            loop.run_until_complete(asyncio.gather(*asyncio.all_tasks(loop)))

def get_well_position(row, col, flip_rows):
    """Convert row and column indices to well plate format (e.g., A1, A2, ..., H12).
    Adjusts for the flipped orientation (bottom to top, left to right)."""
    if flip_rows:
        # Flip the row (so row 0 is at the bottom of the plate)
        flipped_row = 8 - 1 - row
        # Convert the flipped row index to a letter (A to H)
        row_letter = chr(ord('A') + flipped_row)

        # Convert column index to a number (1 to 12)
        col_number = col + 1
    else:
        row_letter = chr(ord('A') + row)
        # Convert column index to a number (1 to 12)
        col_number = 12 - col

    return f"{row_letter}{col_number}"

def process_cell(args):
    """Process a single cell in the grid."""
    box_code_image, cropped_image, row, col, cell_height, cell_width, flip_rows = args
    y1, y2 = row * cell_height, (row + 1) * cell_height
    x1, x2 = col * cell_width, (col + 1) * cell_width

    well = cropped_image[y1:y2, x1:x2]

    if row == 5 and col == 5:
        cv2.imshow(f"cropped_image", cropped_image)
        cv2.waitKey(0)
        cv2.destroyAllWindows()

        cv2.imshow(f"box code", box_code_image)
        cv2.waitKey(0)
        cv2.destroyAllWindows()

        # # show the image
        # cv2.imshow(get_well_position(row,col,flip_rows), well)
        # cv2.waitKey(0)
        # cv2.destroyAllWindows()

    # Decode QR code
        # from pylibdmtx documentation (in wrapper.py):
        # DmtxSymbol12x12 = 1
        # DmtxSymbol14x14 = 2
        # shape=1 for Thermo (thermo codes are 12x12)
        # shape=2 for Altemis (altemis codes are 14x14)
    decoded_objects = decode(well, max_count=1, shape=1)
    if decoded_objects:
        qr_code_data = decoded_objects[0].data.decode('utf-8')
        print("results: ", decoded_objects[0])
    else:
        qr_code_data = ""
        # # show the image
        # cv2.imshow(f"missed", well)
        # cv2.waitKey(0)
        # cv2.destroyAllWindows()

    # Get the well position in "A1" format
    well_position = get_well_position(row, col, flip_rows)

    return well_position, qr_code_data

def adjust_brightness_contrast(image, alpha=2, beta=5):
    """Adjust brightness and contrast using alpha (contrast) and beta (brightness)."""
    return cv2.convertScaleAbs(image, alpha=alpha, beta=beta)

def gamma_correction(image, gamma=1.5):
    # Build a lookup table to apply gamma correction
    inv_gamma = 1.0 / gamma
    table = np.array([(i / 255.0) ** inv_gamma * 255 for i in np.arange(0, 256)]).astype("uint8")
    # Apply gamma correction
    return cv2.LUT(image, table)

def process_grid(image_bytes):
    # Convert bytes to a NumPy array and then to an OpenCV image
    image_array = np.frombuffer(image_bytes, np.uint8)
    image = cv2.imdecode(image_array, cv2.IMREAD_UNCHANGED)

    # Get box_code
    # Altemis position 1
    flip_rows = True
    box_code_top_left = (2300, 4500)
    box_code_bottom_right = (2450, 4650)
    box_code_image = image[box_code_top_left[1]:box_code_bottom_right[1], box_code_top_left[0]:box_code_bottom_right[0]]
    box_code_image = cv2.fastNlMeansDenoising(box_code_image, None, 10, 3, 7)

    # box codes for both Altemis and Thermo are 14x14, so shape=2 for decode()
    decoded_box_code = decode(box_code_image, max_count=1, shape=2)
    print("====Box Code: Altemis Position 1====")
    if decoded_box_code:
        box_code_data = decoded_box_code[0].data.decode('utf-8')
    else:
        print("====Box Code: Altemis Position 2====")
        # Altemis position 2
        box_code_top_left = (1040, 2400)
        box_code_bottom_right = (1160, 2530)
        box_code_image = image[box_code_top_left[1]:box_code_bottom_right[1], box_code_top_left[0]:box_code_bottom_right[0]]
        box_code_image = cv2.fastNlMeansDenoising(box_code_image, None, 10, 3, 7)

        decoded_box_code = decode(box_code_image, max_count=1, shape=2)
        if decoded_box_code:
            box_code_data = decoded_box_code[0].data.decode('utf-8')
            flip_rows = False
        else:
            print("====Box Code: Thermo Position 1====")
            box_code_top_left = (920, 2050)
            box_code_bottom_right = (1090, 2220)
            box_code_image = image[box_code_top_left[1]:box_code_bottom_right[1], box_code_top_left[0]:box_code_bottom_right[0]]
            decoded_box_code = decode(box_code_image, max_count=1, shape=2)
            if decoded_box_code:
                box_code_data = decoded_box_code[0].data.decode('utf-8')
                flip_rows = True
            else:
                print("====Box Code: Thermo Position 2====")
                box_code_top_left = (2420, 4840 )
                box_code_bottom_right = (2575, 5000)
                box_code_image = image[box_code_top_left[1]:box_code_bottom_right[1], box_code_top_left[0]:box_code_bottom_right[0]]
                decoded_box_code = decode(box_code_image, max_count=1, shape=2)
                if decoded_box_code:
                    box_code_data = decoded_box_code[0].data.decode('utf-8')
                    flip_rows = False
                else:
                    box_code_data = ""

    # Define the coordinates for cropping out the boundary
    # boundaries for 600 resolution
    boundary_top_left = (900, 2240)  
    boundary_bottom_right = (2600, 4800) 
    flip_rows = True
    
    # boundaries for 300 resolution
    # boundary_top_left = (450, 1120)  
    # boundary_bottom_right = (1300, 2400)   
    box_code_data=""
    box_code_image=image
 
    # Crop out the boundary from the image
    cropped_image = image[boundary_top_left[1]:boundary_bottom_right[1], boundary_top_left[0]:boundary_bottom_right[0]]

    # rotate image 90 degrees
    cropped_image = cv2.rotate(cropped_image, cv2.ROTATE_90_CLOCKWISE)

    # Scale and process the image
    cropped_image = gamma_correction(cropped_image)
    cropped_image = adjust_brightness_contrast(cropped_image, alpha=2, beta=5)

    # Define grid parameters
    num_rows, num_cols = 8, 12  
    cell_height = cropped_image.shape[0] // num_rows
    cell_width = cropped_image.shape[1] // num_cols

    args = [
        (box_code_image, cropped_image, row, col, cell_height, cell_width, flip_rows)
        for row in range(num_rows)
        for col in range(num_cols)
    ]

    qr_code_map = {}

    with ProcessPoolExecutor() as executor:
        results = executor.map(process_cell, args)

    for well_position, qr_code_data in results:
        qr_code_map[well_position] = qr_code_data

    return box_code_data, qr_code_map

def process_image(file_bytes):
    """Process the image and return the box code and QR codes."""
    box_code, qr_codes = process_grid(file_bytes)
    return box_code, qr_codes

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Use lifespan to monitor folder and handle startup."""
    print(f"Started monitoring folder: {folder_path}")
    event_handler = FileHandler()
    observer = Observer()
    observer.schedule(event_handler, folder_path, recursive=False)
    observer.start()

    try:
        yield
    finally:
        observer.stop()
        observer.join()

app = FastAPI(lifespan=lifespan)

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """WebSocket endpoint for real-time updates."""
    await websocket.accept()
    websocket_clients.append(websocket)

    try:
        while True:
            # Keep the WebSocket connection alive
            await websocket.receive_text()
    except WebSocketDisconnect:
        websocket_clients.remove(websocket)
        print(f"Client disconnected")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)

# run with this command
# python main.py