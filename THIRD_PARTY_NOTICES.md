# Third-party components

ReelKit is original software. It includes no code from copyleft-licensed projects (GPL/AGPL).

## Shipped with the plugin
| Component | Licence | Licence file |
|---|---|---|
| Anton | SIL Open Font License 1.1 | licences/Anton-OFL.txt |
| Bebas Neue | SIL Open Font License 1.1 | licences/BebasNeue-OFL.txt |
| Archivo Black | SIL Open Font License 1.1 | licences/ArchivoBlack-OFL.txt |
| Poppins | SIL Open Font License 1.1 | licences/Poppins-OFL.txt |
| DM Serif Display | SIL Open Font License 1.1 | licences/DMSerifDisplay-OFL.txt |
| Permanent Marker | Apache 2.0 | licences/PermanentMarker-LICENSE.txt |
| Comic Relief Bold | SIL OFL 1.1 | licences/ComicRelief-OFL.txt |
| Space Mono | SIL Open Font License 1.1 | licences/SpaceMono-OFL.txt |
| “Selfie Segmentation” cut-out model (Google MediaPipe) | Apache 2.0 | models/selfie_segmentation.tflite, see https://github.com/google-ai-edge/mediapipe |
| Haar face detection model (OpenCV) | Intel License Agreement (BSD-style) | header of models/haarcascade_frontalface_default.xml |

OFL fonts may be bundled with software that is sold. They may not be sold on their own.

## Installed on the user's machine (not included)
| Component | Licence |
|---|---|
| ffmpeg (avec libass) | LGPL 2.1+ / GPL depending on the build. Called as an external program, not integrated into the code |
| faster-whisper + Whisper models | MIT |
| OpenCV (opencv-python-headless) | Apache 2.0 |
| NumPy | BSD-3 |
| Pillow | MIT-CMU |

Sound effects are generated mathematically at render time (no third-party audio files).
