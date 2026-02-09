import cv2
import numpy as np
import mediapipe as mp
import geojson
from shapely.geometry import Point, shape
from math import radians, sin, cos, sqrt, atan2

# ==============================
# CONFIG
# ==============================
MAP_W, MAP_H = 1000, 500
GEO_FILE = "countries.geojson"
FLIGHT_SPEED_KMH = 900

# ------------------------------
# FIXED CAMERA CALIBRATION
# ------------------------------
CAM_POINTS = np.array([
    [1, 4],
    [638, 3],
    [635, 475],
    [5, 475]
], dtype=np.float32)

MAP_POINTS = np.array([
    [0, 0],
    [MAP_W, 0],
    [MAP_W, MAP_H],
    [0, MAP_H]
], dtype=np.float32)

H, _ = cv2.findHomography(CAM_POINTS, MAP_POINTS)

# ==============================
# LOAD MAP
# ==============================
map_img = cv2.imread("map.jpg")
map_img = cv2.resize(map_img, (MAP_W, MAP_H))

# ==============================
# LOAD COUNTRIES (OPTIMIZED)
# ==============================
countries = []
with open(GEO_FILE, "r", encoding="utf-8") as f:
    geo = geojson.load(f)

for feature in geo["features"]:
    geom = shape(feature["geometry"])
    countries.append({
        "name": feature["properties"]["NAME"],
        "geom": geom,
        "bbox": geom.bounds,
        "centroid": geom.centroid
    })

# ==============================
# MEDIAPIPE
# ==============================
mp_hands = mp.solutions.hands
mp_draw = mp.solutions.drawing_utils
hands = mp_hands.Hands(max_num_hands=1)

# ==============================
# FLIGHT TIME
# ==============================
def flight_time(c1, c2):
    R = 6371
    lat1, lon1 = c1["centroid"].y, c1["centroid"].x
    lat2, lon2 = c2["centroid"].y, c2["centroid"].x

    dlat = radians(lat2 - lat1)
    dlon = radians(lon2 - lon1)
    a = sin(dlat/2)**2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlon/2)**2
    return (2 * R * atan2(sqrt(a), sqrt(1-a))) / FLIGHT_SPEED_KMH

# ==============================
# UI BUTTONS
# ==============================
buttons = {
    "RESET": (20, 450, 120, 490),
    "FLIGHT": (140, 450, 300, 490),
    "EXIT": (320, 450, 420, 490)
}

selected = []
flight_mode = True
running = True

def draw_buttons(img):
    for name, (x1,y1,x2,y2) in buttons.items():
        cv2.rectangle(img, (x1,y1), (x2,y2), (50,50,50), -1)
        cv2.putText(img, name, (x1+10,y2-12),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255,255,255), 2)

def mouse_click(event, x, y, flags, param):
    global selected, flight_mode, running
    if event == cv2.EVENT_LBUTTONDOWN:
        for name, (x1,y1,x2,y2) in buttons.items():
            if x1 <= x <= x2 and y1 <= y <= y2:
                if name == "RESET":
                    selected.clear()
                elif name == "FLIGHT":
                    flight_mode = not flight_mode
                elif name == "EXIT":
                    running = False

cv2.namedWindow("Interactive Map")
cv2.setMouseCallback("Interactive Map", mouse_click)

# ==============================
# WEBCAM
# ==============================
cap = cv2.VideoCapture(0)

# ==============================
# MAIN LOOP
# ==============================
while running:
    ret, frame = cap.read()
    if not ret:
        break

    frame = cv2.flip(frame, 1)
    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    results = hands.process(rgb)

    map_disp = map_img.copy()
    draw_buttons(map_disp)

    if results.multi_hand_landmarks:
        hand = results.multi_hand_landmarks[0]
        tip = hand.landmark[8]

        h, w, _ = frame.shape
        fx, fy = int(tip.x*w), int(tip.y*h)

        cam_pt = np.array([[[fx, fy]]], dtype=np.float32)
        map_pt = cv2.perspectiveTransform(cam_pt, H)
        mx, my = int(map_pt[0][0][0]), int(map_pt[0][0][1])

        lon = (mx / MAP_W) * 360 - 180
        lat = 90 - (my / MAP_H) * 180
        p = Point(lon, lat)

        detected = None
        for c in countries:
            minx,miny,maxx,maxy = c["bbox"]
            if minx <= lon <= maxx and miny <= lat <= maxy:
                if c["geom"].contains(p):
                    detected = c
                    break

        if detected:
            cv2.circle(map_disp, (mx,my), 6, (0,255,0), -1)
            cv2.putText(map_disp, detected["name"], (mx+10,my-10),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0,255,0), 2)

            if not selected or selected[-1]["name"] != detected["name"]:
                selected.append(detected)
                if len(selected) > 2:
                    selected = selected[-2:]

        mp_draw.draw_landmarks(frame, hand, mp_hands.HAND_CONNECTIONS)

    if flight_mode and len(selected) == 2:
        t = flight_time(selected[0], selected[1])
        text = f"{selected[0]['name']} → {selected[1]['name']} : {t:.1f} hrs"
        cv2.putText(map_disp, text, (450, 40),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.9, (255,0,0), 2)

    cv2.imshow("Webcam", frame)
    cv2.imshow("Interactive Map", map_disp)

    if cv2.waitKey(1) & 0xFF == ord("q"):
        break

cap.release()
cv2.destroyAllWindows()
