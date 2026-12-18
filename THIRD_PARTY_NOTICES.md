# 함께 쓰는 오픈소스

문서도우미 자체는 MIT 라이선스이고, 아래 오픈소스 라이브러리를 사용합니다.
배포용 실행 파일(exe)에는 이 라이브러리들이 함께 들어 있습니다.

| 라이브러리 | 하는 일 | 라이선스 |
| --- | --- | --- |
| [PySide6 (Qt for Python)](https://doc.qt.io/qtforpython-6/) | 화면 | LGPL-3.0 |
| [pikepdf](https://github.com/pikepdf/pikepdf) (+ QPDF) | PDF 합치기·나누기·용량 줄이기 | MPL-2.0 (QPDF: Apache-2.0) |
| [pypdfium2](https://github.com/pypdfium2-team/pypdfium2) (+ PDFium) | PDF를 이미지·글자로 바꾸기 | Apache-2.0 / BSD-3-Clause |
| [Pillow](https://python-pillow.github.io/) | 이미지 읽기·쓰기 | MIT-CMU |
| [img2pdf](https://gitlab.mister-muffin.de/josch/img2pdf) | 이미지를 손실 없이 PDF로 | LGPL-3.0 |
| [pillow-heif](https://github.com/bigcat88/pillow_heif) (+ libheif) | 아이폰 사진(HEIC) 읽기 | BSD-3-Clause (libheif: LGPL-3.0) |
| [pywin32](https://github.com/mhammond/pywin32) | 한글·MS 오피스 자동화 | PSF-2.0 |

LGPL 라이브러리(PySide6, img2pdf, libheif)는 고치지 않고 그대로 사용합니다.
이 저장소의 소스와 `requirements.txt`로 누구나 해당 라이브러리를 다른 버전으로 바꿔 다시 빌드할 수 있습니다.

한글(HWP)·파워포인트·워드·엑셀 문서를 PDF로 바꾸는 기능은 사용자의 PC에 설치된
한컴오피스 / Microsoft Office를 불러서 처리합니다. 이 프로그램들은 문서도우미에 포함되어 있지 않으며,
각 회사의 상표와 제품입니다.
