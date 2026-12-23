"""Find-by-name benchmark on COCO val photos: for each image, ask for one object name; top box must hit (IoU>0.5)."""
import io, json, sys, time
import numpy as np, pyarrow.parquet as pq, torch
from PIL import Image
torch.set_num_threads(4)
CLASSES = {41: "cup", 39: "bottle", 45: "bowl", 65: "remote control"}
N = int(sys.argv[2]) if len(sys.argv) > 2 else 30

def iou(a, b):
    w = min(a[2], b[2]) - max(a[0], b[0]); h = min(a[3], b[3]) - max(a[1], b[1])
    if w <= 0 or h <= 0: return 0.0
    i = w * h; return i / ((a[2]-a[0])*(a[3]-a[1]) + (b[2]-b[0])*(b[3]-b[1]) - i)

def samples():
    t = pq.read_table("/tmp/coco/data/val-00000-of-00002-c4f2e391ee4aba11.parquet")
    rows = t.to_pylist()
    rng = np.random.default_rng(0); order = rng.permutation(len(rows))
    out = []
    for cid, name in CLASSES.items():
        pos, neg = [], []
        for i in order:
            r = rows[i]; o = r["objects"]
            boxes = [b for c, b, a in zip(o["category"], o["bbox"], o["area"]) if c == cid]
            big = [b for c, b, a in zip(o["category"], o["bbox"], o["area"]) if c == cid and a > 2000]
            if big and len(pos) < N: pos.append((r, name, boxes))
            elif not boxes and len(neg) < N: neg.append((r, name, []))
            if len(pos) >= N and len(neg) >= N: break
        out += pos + neg
    return out

def hf_zero_shot(mid):
    from transformers import AutoProcessor, AutoModelForZeroShotObjectDetection
    proc = AutoProcessor.from_pretrained(mid); model = AutoModelForZeroShotObjectDetection.from_pretrained(mid).eval()
    typ = model.config.model_type
    def run(img, name):
        if typ == "omdet-turbo":
            labels = [name, "robot arm", "hand", "person", "table"]
            inp = proc(images=img, text=labels, task=f"Detect {name}.", return_tensors="pt")
            with torch.no_grad(): out = model(**inp)
            r = proc.post_process_grounded_object_detection(out, text_labels=[labels], target_sizes=[img.size[::-1]], threshold=0.05, nms_threshold=0.3)[0]
            return [(float(s), [float(v) for v in b]) for s, l, b in zip(r["scores"], r["text_labels"], r["boxes"]) if l == name]
        if typ in ("owlvit", "owlv2"):
            inp = proc(text=[[f"a photo of a {name}"]], images=img, return_tensors="pt")
            with torch.no_grad(): out = model(**inp)
            size = max(img.size)  # owlv2 pads to square
            ts = torch.tensor([[size, size]]) if typ == "owlv2" else torch.tensor([img.size[::-1]])
            r = proc.post_process_grounded_object_detection(out, threshold=0.01, target_sizes=ts)[0]
            return [(float(s), [float(v) for v in b]) for s, b in zip(r["scores"], r["boxes"])]
        inp = proc(images=img, text=name + ".", return_tensors="pt")
        with torch.no_grad(): out = model(**inp)
        r = proc.post_process_grounded_object_detection(out, inp.input_ids, threshold=0.05, text_threshold=0.05, target_sizes=[img.size[::-1]])[0]
        return [(float(s), [float(v) for v in b]) for s, b in zip(r["scores"], r["boxes"])]
    return run

def rfdetr_nano():
    from rfdetr import RFDETRNano
    from rfdetr.utilities.class_names import COCO_CLASSES
    m = RFDETRNano()
    names = {v: k for k, v in COCO_CLASSES.items()}
    def run(img, name):
        d = m.predict(img, threshold=0.05)
        want = names["remote" if name == "remote control" else name]
        return [(float(s), [float(v) for v in b]) for s, c, b in zip(d.confidence, d.class_id, d.xyxy) if int(c) == want]
    return run

MODELS = {"omdet": lambda: hf_zero_shot("omlab/omdet-turbo-swin-tiny-hf"), "llmdet": lambda: hf_zero_shot("iSEE-Laboratory/llmdet_tiny"),
          "owlvit32": lambda: hf_zero_shot("google/owlvit-base-patch32"), "owlv2": lambda: hf_zero_shot("google/owlv2-base-patch16-ensemble"),
          "mmgdino": lambda: hf_zero_shot("openmmlab-community/mm_grounding_dino_tiny_o365v1_goldg"), "rfdetr_nano": rfdetr_nano}
key = sys.argv[1]
run = MODELS[key]()
res = []
for r, name, boxes in samples():
    img = Image.open(io.BytesIO(r["image"]["bytes"])).convert("RGB")
    t0 = time.time(); dets = run(img, name); dt = time.time() - t0
    top = max(dets, default=None)
    res.append({"id": r["image_id"], "name": name, "pos": bool(boxes), "score": top[0] if top else 0.0,
                "hit": bool(top and any(iou(top[1], b) > 0.5 for b in boxes)), "t": dt})
json.dump(res, open(f"/tmp/coco/res_{key}.json", "w"))
print(key, "done", len(res), "median s", np.median([x["t"] for x in res]))
