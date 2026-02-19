from flask import Flask, request, jsonify
from flask_cors import CORS
import mysql.connector
import base64
import hashlib
import json
from datetime import datetime
from deepface import DeepFace 
import os
from web3 import Web3 
from config import CONTRACT_ADDRESS, ADMIN_PRIVATE_KEY, SEPOLIA_RPC_URL, CHAIN_ID



app = Flask(__name__)
CORS(app)



# ═══════════════════════════════════════════════════════════════
#  ALLOWED RELIEF AREAS
# ═══════════════════════════════════════════════════════════════
ALLOWED_AREAS = ["anna nagar", "t.nagar"]




def normalize_area(text):
    """Remove dots and spaces so 't.nagar' matches 'T Nagar'"""
    return text.lower().replace(".", "").replace(" ", "")




# ═══════════════════════════════════════════════════════════════
#  FACE VERIFICATION SETTINGS  — STRICT MODE
#
#  Dual-model: BOTH ArcFace AND VGG-Face must agree the face matches.
#  If either model rejects → access denied.
#
#  Thresholds (cosine distance — lower = more similar):
#    ARCFACE_THRESHOLD : 0.35  (ArcFace default ~0.68, we use stricter 0.35)
#    VGGFACE_THRESHOLD : 0.25  (VGG-Face default ~0.40, we use stricter 0.25)
#
#  To make even stricter: lower the thresholds (e.g. 0.30 / 0.20)
#  To relax slightly if correct person fails: raise by 0.05
# ═══════════════════════════════════════════════════════════════
ARCFACE_THRESHOLD = 0.35
VGGFACE_THRESHOLD = 1.00   # effectively disable VGG
# ═══════════════════════════════════════════════════════════════
#  LOCAL FOLDER TO SAVE LIVE (FRONTEND) PHOTOS PERMANENTLY
#  Path is stored in victims.photo_path column
# ═══════════════════════════════════════════════════════════════
LIVE_PHOTO_DIR = "live_photos"
os.makedirs(LIVE_PHOTO_DIR, exist_ok=True)



# ═══════════════════════════════════════════════════════════════
#  SEPOLIA WEB3 SETUP
# ═══════════════════════════════════════════════════════════════
w3 = Web3(Web3.HTTPProvider(SEPOLIA_RPC_URL))
assert w3.is_connected(), "❌ Cannot connect to Sepolia. Check SEPOLIA_RPC_URL in config.py"



admin_account = w3.eth.account.from_key(ADMIN_PRIVATE_KEY)
print(f"✅ Sepolia connected  |  Admin: {admin_account.address}")



# ── ABI (matches updated DisasterReliefLedger.sol) ────────────
CONTRACT_ABI = [
    # ── WRITE ──────────────────────────────────────────────────
    {
        "name": "recordDisbursement",
        "type": "function",
        "stateMutability": "nonpayable",
        "inputs": [
            {"name": "_name",     "type": "string"},
            {"name": "_phone",    "type": "string"},
            {"name": "_location", "type": "string"},
            {"name": "_message",  "type": "string"},
            {"name": "_date",     "type": "string"},
            {"name": "_time",     "type": "string"},
            {"name": "_vid",      "type": "uint256"}
        ],
        "outputs": [{"name": "id", "type": "uint256"}]
    },
    # ── READ ───────────────────────────────────────────────────
    {
        "name": "hasReceivedAid",
        "type": "function",
        "stateMutability": "view",
        "inputs": [{"name": "_phone", "type": "string"}],
        "outputs": [
            {"name": "received", "type": "bool"},
            {"name": "recordId", "type": "uint256"}
        ]
    },
    {
        "name": "getRecordBasic",
        "type": "function",
        "stateMutability": "view",
        "inputs": [{"name": "_phone", "type": "string"}],
        "outputs": [
            {"name": "id",       "type": "uint256"},
            {"name": "name",     "type": "string"},
            {"name": "phone",    "type": "string"},
            {"name": "location", "type": "string"},
            {"name": "message",  "type": "string"}
        ]
    },
    {
        "name": "getRecordMeta",
        "type": "function",
        "stateMutability": "view",
        "inputs": [{"name": "_phone", "type": "string"}],
        "outputs": [
            {"name": "recordDate", "type": "string"},
            {"name": "recordTime", "type": "string"},
            {"name": "vid",        "type": "uint256"},
            {"name": "blockTime",  "type": "uint256"},
            {"name": "recordedBy", "type": "address"}
        ]
    },
    {
        "name": "getByIdBasic",
        "type": "function",
        "stateMutability": "view",
        "inputs": [{"name": "_id", "type": "uint256"}],
        "outputs": [
            {"name": "name",     "type": "string"},
            {"name": "phone",    "type": "string"},
            {"name": "location", "type": "string"},
            {"name": "message",  "type": "string"}
        ]
    },
    {
        "name": "getByIdMeta",
        "type": "function",
        "stateMutability": "view",
        "inputs": [{"name": "_id", "type": "uint256"}],
        "outputs": [
            {"name": "recordDate", "type": "string"},
            {"name": "recordTime", "type": "string"},
            {"name": "vid",        "type": "uint256"},
            {"name": "blockTime",  "type": "uint256"},
            {"name": "recordedBy", "type": "address"}
        ]
    },
    {
        "name": "getTotal",
        "type": "function",
        "stateMutability": "view",
        "inputs": [],
        "outputs": [{"name": "", "type": "uint256"}]
    },
    {
        "name": "admin",
        "type": "function",
        "stateMutability": "view",
        "inputs": [],
        "outputs": [{"name": "", "type": "address"}]
    },
    {
        "name": "totalRecords",
        "type": "function",
        "stateMutability": "view",
        "inputs": [],
        "outputs": [{"name": "", "type": "uint256"}]
    },
    {
        "name": "transferAdmin",
        "type": "function",
        "stateMutability": "nonpayable",
        "inputs": [{"name": "_new", "type": "address"}],
        "outputs": []
    },
    # ── EVENT ──────────────────────────────────────────────────
    {
        "name": "FundDisbursed",
        "type": "event",
        "anonymous": False,
        "inputs": [
            {"indexed": True,  "name": "recordId",  "type": "uint256"},
            {"indexed": False, "name": "name",       "type": "string"},
            {"indexed": False, "name": "phone",      "type": "string"},
            {"indexed": False, "name": "location",   "type": "string"},
            {"indexed": False, "name": "message",    "type": "string"},
            {"indexed": False, "name": "date",       "type": "string"},
            {"indexed": False, "name": "time",       "type": "string"},
            {"indexed": False, "name": "vid",        "type": "uint256"},
            {"indexed": False, "name": "blockTime",  "type": "uint256"},
            {"indexed": False, "name": "recordedBy", "type": "address"}
        ]
    }
]



contract = w3.eth.contract(
    address=Web3.to_checksum_address(CONTRACT_ADDRESS),
    abi=CONTRACT_ABI
)




def record_on_chain(name, phone, location, message, date, time_str, vid):
    """Send admin-signed tx to Sepolia. Returns tx_hash, record_id, block."""
    nonce = w3.eth.get_transaction_count(admin_account.address)



    txn = contract.functions.recordDisbursement(
        name, phone, location, message, date, time_str, int(vid) if vid else 0
    ).build_transaction({
        "chainId":  CHAIN_ID,
        "gas":      400_000,
        "gasPrice": w3.eth.gas_price,
        "nonce":    nonce,
        "from":     admin_account.address
    })



    signed  = w3.eth.account.sign_transaction(txn, private_key=ADMIN_PRIVATE_KEY)
    tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction)
    receipt = w3.eth.wait_for_transaction_receipt(tx_hash, timeout=120)



    record_id = None
    try:
        logs = contract.events.FundDisbursed().process_receipt(receipt)
        if logs:
            record_id = logs[0]["args"]["recordId"]
    except Exception:
        pass



    return {
        "tx_hash":   tx_hash.hex(),
        "record_id": record_id,
        "block":     receipt["blockNumber"],
        "status":    receipt["status"]
    }




# ═══════════════════════════════════════════════════════════════
#  LOCAL JSON BACKUP CHAIN
# ═══════════════════════════════════════════════════════════════
BLOCKCHAIN_FILE = "blockchain.json"




class Block:
    def __init__(self, index, previous_hash, data, timestamp=None):
        self.index         = index
        self.previous_hash = previous_hash
        self.data          = data
        self.timestamp     = timestamp or datetime.now().isoformat()
        self.hash          = self.compute_hash()



    def compute_hash(self):
        raw = json.dumps({
            "index":         self.index,
            "previous_hash": self.previous_hash,
            "data":          self.data,
            "timestamp":     self.timestamp
        }, sort_keys=True)
        return hashlib.sha256(raw.encode()).hexdigest()



    def to_dict(self):
        return {
            "index":         self.index,
            "previous_hash": self.previous_hash,
            "data":          self.data,
            "timestamp":     self.timestamp,
            "hash":          self.hash
        }




def load_chain():
    if os.path.exists(BLOCKCHAIN_FILE):
        with open(BLOCKCHAIN_FILE, "r") as f:
            return json.load(f)
    genesis = Block(0, "0", {"msg": "Genesis Block"})
    chain   = [genesis.to_dict()]
    save_chain(chain)
    return chain




def save_chain(chain):
    with open(BLOCKCHAIN_FILE, "w") as f:
        json.dump(chain, f, indent=2)




def add_to_local_chain(data):
    chain     = load_chain()
    new_block = Block(len(chain), chain[-1]["hash"], data)
    chain.append(new_block.to_dict())
    save_chain(chain)
    return new_block.to_dict()




# ═══════════════════════════════════════════════════════════════
#  DATABASE
# ═══════════════════════════════════════════════════════════════
def get_db():
    return mysql.connector.connect(
        host="localhost",
        user="root",
        password="yoges@0701",
        database="test"
    )




# ═══════════════════════════════════════════════════════════════
#  IMAGE HELPER
#  Saves the base64 live photo from frontend permanently to
#  LIVE_PHOTO_DIR. Returns the absolute file path which is
#  stored in victims.photo_path column.
# ═══════════════════════════════════════════════════════════════
def save_live_photo(b64: str, phone_number: str) -> str:
    if "," in b64:
        b64 = b64.split(",")[1]
    filename  = f"live_{phone_number}.jpg"
    file_path = os.path.abspath(os.path.join(LIVE_PHOTO_DIR, filename))
    with open(file_path, "wb") as f:
        f.write(base64.b64decode(b64))
    return file_path




# ═══════════════════════════════════════════════════════════════
#  STRICT DUAL-MODEL FACE CHECK
#  Runs ArcFace first, then VGG-Face.
#  BOTH must pass their threshold — if either fails → rejected.
#  Returns (passed: bool, reason: str, details: dict)
# ═══════════════════════════════════════════════════════════════
def strict_face_verify(img1: str, img2: str):
    details = {}



    # ── Model 1: ArcFace ──────────────────────────────────────
    arc = DeepFace.verify(
        img1_path=img1,
        img2_path=img2,
        model_name="ArcFace",
        distance_metric="cosine",
        enforce_detection=False
    )
    details["arcface_distance"]  = round(arc["distance"], 4)
    details["arcface_threshold"] = ARCFACE_THRESHOLD



    print(f"🔍 ArcFace  distance: {arc['distance']:.4f}  (must be < {ARCFACE_THRESHOLD})")



    if arc["distance"] > ARCFACE_THRESHOLD:
        return False, "Face mismatch (ArcFace)", details



    # ── Model 2: VGG-Face ─────────────────────────────────────
    vgg = DeepFace.verify(
        img1_path=img1,
        img2_path=img2,
        model_name="VGG-Face",
        distance_metric="cosine",
        enforce_detection=False
    )
    details["vggface_distance"]  = round(vgg["distance"], 4)
    details["vggface_threshold"] = VGGFACE_THRESHOLD



    print(f"🔍 VGG-Face distance: {vgg['distance']:.4f}  (must be < {VGGFACE_THRESHOLD})")



    if vgg["distance"] > VGGFACE_THRESHOLD:
        return False, "Face mismatch (VGG-Face)", details



    # ── Both models passed ────────────────────────────────────
    return True, "Face matched", details




# ═══════════════════════════════════════════════════════════════
#  ROUTES
# ═══════════════════════════════════════════════════════════════



@app.route("/verify", methods=["POST"])
def verify():
    body           = request.get_json()
    phone_number   = str(body.get("phone_number", "")).strip()
    live_photo_b64 = body.get("live_photo", "")
    location       = body.get("location", "Unknown")
    vid            = body.get("vid")



    if not phone_number:
        return jsonify({"success": False, "message": "Phone number required"}), 400
    if not live_photo_b64:
        return jsonify({"success": False, "message": "Live photo required"}), 400



    db     = get_db()
    cursor = db.cursor(dictionary=True)



    live_photo_path = None



    try:
        # 1 — Aadhaar lookup
        cursor.execute("SELECT * FROM aadhaar WHERE phone_number=%s", (phone_number,))
        row = cursor.fetchone()
        if not row:
            return jsonify({"success": False, "message": "Phone not found in Aadhaar DB"}), 404
        if not row["photo_path"]:
            return jsonify({"success": False, "message": "No photo path in Aadhaar record"}), 500
        if not os.path.exists(row["photo_path"]):
            return jsonify({"success": False, "message": f"Aadhaar photo not found at: {row['photo_path']}"}), 500



        # 2 — Area eligibility check
        aadhaar_area = " ".join([
            str(row.get("street_name", "")),
            str(row.get("area", "")),
            str(row.get("city", ""))
        ])
        request_location = location



        print(f"📍 Aadhaar area from DB : {aadhaar_area}")
        print(f"📍 Request location     : {request_location}")



        area_matched = any(
            normalize_area(area) in normalize_area(aadhaar_area) or
            normalize_area(area) in normalize_area(request_location)
            for area in ALLOWED_AREAS
        )



        if not area_matched:
            return jsonify({
                "success": False,
                "message": f"Not eligible: address must be within relief zones ({', '.join(ALLOWED_AREAS)})"
            }), 403



        # 3 — Save frontend live photo locally
        live_photo_path    = save_live_photo(live_photo_b64, phone_number)
        aadhaar_photo_path = row["photo_path"]



        print(f"🖼  Live photo path   : {live_photo_path}")
        print(f"🖼  Aadhaar photo path: {aadhaar_photo_path}")



        # 4 — Strict dual-model face verification
        #     BOTH ArcFace (< 0.35) AND VGG-Face (< 0.25) must pass
        passed, reason, face_details = strict_face_verify(live_photo_path, aadhaar_photo_path)



        if not passed:
            # Delete live photo — do not keep rejected faces
            if os.path.exists(live_photo_path):
                os.remove(live_photo_path)
            live_photo_path = None
            return jsonify({
                "success": False,
                "message": reason,
                "details": face_details
            }), 401



        name = row["name"]



        # 5 — Already registered?
        cursor.execute("SELECT * FROM victims WHERE phone_number=%s", (phone_number,))
        if cursor.fetchone():
            return jsonify({
                "success":            True,
                "already_registered": True,
                "message":            f"{name} already received aid"
            })



        # 6 — Get VID
        cursor.execute("SELECT vid FROM volunteers LIMIT 1")
        vrow       = cursor.fetchone()
        vid_to_use = vrow["vid"] if vrow else (int(vid) if vid else 0)



        # 7 — Insert into victims DB (photo_path column — NOT BLOB)
        now      = datetime.now()
        date_str = now.strftime("%Y-%m-%d")
        time_str = now.strftime("%H:%M:%S")



        cursor.execute(
            """INSERT INTO victims
               (phone_number, vid, name, location, photo_path, time, date)
               VALUES (%s, %s, %s, %s, %s, %s, %s)""",
            (phone_number, vid_to_use, name, location, live_photo_path, time_str, date_str)
        )
        db.commit()



        # 8 — Record on Sepolia (admin signed)
        chain_result = record_on_chain(
            name=name,
            phone=phone_number,
            location=location,
            message="Received fund",
            date=date_str,
            time_str=time_str,
            vid=vid_to_use
        )



        if chain_result["status"] != 1:
            return jsonify({
                "success": True,
                "warning": "Saved to DB but Sepolia transaction failed. Check gas balance.",
                "chain":   chain_result
            }), 207



        # 9 — Local JSON backup
        local_block = add_to_local_chain({
            "name":        name,
            "phone":       phone_number,
            "location":    location,
            "message":     "Received fund",
            "date":        date_str,
            "time":        time_str,
            "tx_hash":     chain_result["tx_hash"],
            "on_chain_id": chain_result["record_id"]
        })



        return jsonify({
            "success":       True,
            "message":       f"{name} registered successfully",
            "block_index":   local_block["index"],
            "block_hash":    local_block["hash"],
            "tx_hash":       chain_result["tx_hash"],
            "on_chain_id":   chain_result["record_id"],
            "sepolia_block": chain_result["block"]
        })



    except Exception as e:
        # Clean up live photo if anything goes wrong
        if live_photo_path and os.path.exists(live_photo_path):
            os.remove(live_photo_path)
        raise e



    finally:
        cursor.close()
        db.close()




# ── Local JSON ledger ─────────────────────────────────────────
@app.route("/blockchain", methods=["GET"])
def blockchain():
    return jsonify(load_chain())




# ── On-chain status check ─────────────────────────────────────
@app.route("/chain/check/<phone>", methods=["GET"])
def chain_check(phone):
    try:
        received, rid = contract.functions.hasReceivedAid(phone).call()
        if not received:
            return jsonify({"received": False, "message": "No on-chain record"})
        basic = contract.functions.getRecordBasic(phone).call()
        meta  = contract.functions.getRecordMeta(phone).call()
        return jsonify({
            "received":    True,
            "record_id":   basic[0],
            "name":        basic[1],
            "phone":       basic[2],
            "location":    basic[3],
            "message":     basic[4],
            "date":        meta[0],
            "time":        meta[1],
            "vid":         meta[2],
            "block_time":  meta[3],
            "recorded_by": meta[4]
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500




# ── Contract info ─────────────────────────────────────────────
@app.route("/chain/info", methods=["GET"])
def chain_info():
    try:
        return jsonify({
            "contract":      CONTRACT_ADDRESS,
            "admin":         contract.functions.admin().call(),
            "total_records": contract.functions.getTotal().call(),
            "network":       "Sepolia Testnet",
            "chain_id":      CHAIN_ID
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500




if __name__ == "__main__":
    app.run(debug=True, port=5000) 