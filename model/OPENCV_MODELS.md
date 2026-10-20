# Face model assets

The matcher uses OpenCV Zoo's YuNet face detector and SFace face recognizer:

- `face_detection_yunet_2023mar.onnx` (YuNet, MIT license)
- `face_recognition_sface_2021dec.onnx` (SFace, Apache-2.0 license)

The files are loaded from this directory by `MissingChildApp.face_matching`.
The official model descriptions and license files are available at:

- https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet
- https://github.com/opencv/opencv_zoo/tree/main/models/face_recognition_sface

The cosine threshold in the matcher follows OpenCV's SFace example threshold.
The additional best-versus-next-candidate margin is an application rule, not a
separately validated accuracy claim. Validate both against approved,
representative data before relying on matches in real cases.