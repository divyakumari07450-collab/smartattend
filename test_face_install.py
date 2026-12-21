# ===== Checks that the face libraries are installed correctly =====
import sys
print("Python:", sys.version.split()[0])

import numpy
print("numpy:", numpy.__version__)

import cv2
print("opencv:", cv2.__version__)

import dlib
print("dlib:", dlib.__version__)

import face_recognition
print("face_recognition: imported OK")

# Real test: find a face in a blank image (should find 0 faces and not crash)
blank = numpy.zeros((200, 200, 3), dtype=numpy.uint8)
print("Faces found in a blank image:", len(face_recognition.face_locations(blank)))

print("\nAll good. The face libraries are ready.")
