import pymupdf
from  PIL import Image
import io
import base64


class pdf_content:
    pdf_id: str
    text: str
    metadata: dict
    images: list
    def __init__(self, pdf_id="", text="", metadata=None, images=None):
        self.pdf_id = pdf_id
        self.text = text
        self.metadata = metadata if metadata is not None else {}
        self.images = images if images is not None else []


def parsepdf(content, pdf_id):
    pdf = pymupdf.open(stream=content, filetype="pdf")
    
    text = ""
    metadata = pdf.metadata
    images = []
    seen_xrefs = set()  # Prevent duplicates

    for page_num, page in enumerate(pdf):
        text += f"\n--- Page {page_num + 1} ---\n"
        text += page.get_text()
        image_list = page.get_images()
        
        if image_list:
            print(f"[+] Found {len(image_list)} images on page {page.number + 1}")
        else:
            print(f"[!] No images found on page {page.number + 1}")

        for img_index, img_info in enumerate(image_list):
            xref = img_info[0]
            
            # Skip duplicates
            if xref in seen_xrefs:
                continue
            seen_xrefs.add(xref)
            
            try:
                base_image = pdf.extract_image(xref)
                image_bytes = base_image["image"]
                
                # Convert to base64 for JSON serialization
                img_b64 = base64.b64encode(image_bytes).decode('utf-8')
                
                images.append({
                    "data": img_b64,
                    "format": base_image["ext"],  # png, jpeg, etc.
                    "page": page_num + 1,
                    "width": base_image["width"],
                    "height": base_image["height"]
                })
            except Exception as e:
                print(f"[!] Failed to extract image {xref}: {e}")
                continue
    
    pdf.close()
    return pdf_content(pdf_id=pdf_id, text=text, metadata=metadata, images=images)