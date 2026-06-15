import os
import cv2
import time
import json

FACES_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "faces"))
os.makedirs(FACES_DIR, exist_ok=True)
AUTHORIZED_FACE_PATH = os.path.join(FACES_DIR, "authorized.jpg")

# Dynamic import of face_recognition/dlib
try:
    import face_recognition
    HAS_FACE_REC = True
except ImportError:
    HAS_FACE_REC = False

def register_face_from_webcam() -> dict:
    """
    Captures a frame from the webcam and saves it as the authorized face profile.
    """
    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        return {"success": False, "error": "Could not access webcam."}
        
    time.sleep(1.0)  # Let webcam warm up
    
    start_time = time.time()
    face_saved = False
    
    # Try using Haar cascade to ensure there is a face in the shot before registering
    cascade_path = cv2.data.haarcascades + 'haarcascade_frontalface_default.xml'
    face_cascade = cv2.CascadeClassifier(cascade_path)
    
    while time.time() - start_time < 5.0:  # 5-second timeout
        ret, frame = cap.read()
        if not ret:
            continue
            
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        faces = face_cascade.detectMultiScale(gray, 1.3, 5)
        
        if len(faces) > 0:
            # Face detected! Save frame.
            cv2.imwrite(AUTHORIZED_FACE_PATH, frame)
            face_saved = True
            break
            
        time.sleep(0.1)
        
    cap.release()
    
    if face_saved:
        return {"success": True, "message": "Face profile registered successfully."}
    else:
        return {"success": False, "error": "No face detected in camera during registration window."}

def verify_face_once() -> dict:
    """
    Triggers the camera for up to 3 seconds.
    If HAS_FACE_REC is True, performs a face matching check.
    Otherwise, falls back to Haar Cascades face detection (verifying that ANY face is present).
    """
    if not os.path.exists(AUTHORIZED_FACE_PATH):
        # If no face is registered, we default to unlocked so user is not permanently locked out.
        return {
            "authorized": True,
            "name": "Default (No Face Profile Saved)",
            "method": "none",
            "message": "Please register your face via the dashboard."
        }
        
    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        # Fallback to true if camera fails to avoid locking user out, but report warning
        return {
            "authorized": True,
            "name": "User (Webcam Error)",
            "method": "fallback",
            "message": "Could not open camera, unlocked system by default."
        }
        
    time.sleep(0.5)  # Quick warmup
    
    start_time = time.time()
    authorized = False
    method = "face_recognition" if HAS_FACE_REC else "opencv_haar"
    
    if HAS_FACE_REC:
        # Load authorized face and encode
        try:
            auth_image = face_recognition.load_image_file(AUTHORIZED_FACE_PATH)
            auth_encodings = face_recognition.face_encodings(auth_image)
            if not auth_encodings:
                cap.release()
                return {"authorized": False, "name": "Unknown", "method": method, "message": "Registered face profile is invalid."}
            auth_encoding = auth_encodings[0]
        except Exception as e:
            cap.release()
            return {"authorized": False, "name": "Unknown", "method": method, "message": f"Error loading face profile: {str(e)}"}
            
        while time.time() - start_time < 4.0:
            ret, frame = cap.read()
            if not ret:
                continue
                
            # Resize frame for faster face recognition processing
            small_frame = cv2.resize(frame, (0, 0), fx=0.25, fy=0.25)
            # Convert the image from BGR color (which OpenCV uses) to RGB color
            rgb_small_frame = cv2.cvtColor(small_frame, cv2.COLOR_BGR2RGB)
            
            face_locations = face_recognition.face_locations(rgb_small_frame)
            face_encodings = face_recognition.face_encodings(rgb_small_frame, face_locations)
            
            for face_encoding in face_encodings:
                matches = face_recognition.compare_faces([auth_encoding], face_encoding, tolerance=0.6)
                if True in matches:
                    authorized = True
                    break
            if authorized:
                break
            time.sleep(0.1)
    else:
        # Fallback to Haar Cascade Face Detection (Authorize if ANY face is present)
        cascade_path = cv2.data.haarcascades + 'haarcascade_frontalface_default.xml'
        face_cascade = cv2.CascadeClassifier(cascade_path)
        
        while time.time() - start_time < 4.0:
            ret, frame = cap.read()
            if not ret:
                continue
                
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            faces = face_cascade.detectMultiScale(gray, 1.3, 5)
            
            if len(faces) > 0:
                authorized = True
                break
            time.sleep(0.1)
            
    cap.release()
    
    if authorized:
        return {
            "authorized": True,
            "name": "Authorized User" if HAS_FACE_REC else "User (Face Detected)",
            "method": method,
            "message": "Access granted."
        }
    else:
        return {
            "authorized": False,
            "name": "Unknown",
            "method": method,
            "message": "Access denied. Face not recognized."
        }
