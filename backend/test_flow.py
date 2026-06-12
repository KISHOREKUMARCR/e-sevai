import io, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
if os.path.exists("pan_eservice.db"):
    os.remove("pan_eservice.db")
from fastapi.testclient import TestClient
from main import app

c = TestClient(app)
c.__enter__()  # trigger startup event (seeds admin + modules)

# pages
for p in ["/", "/client", "/admin"]:
    assert c.get(p).status_code == 200, p
print("pages OK")

# admin login (seeded)
r = c.post("/api/auth/login", json={"email": "admin@gmail.com", "password": "admin@123"})
assert r.status_code == 200, r.text
admin_tok = r.json()["token"]
assert r.json()["role"] == "admin"
print("admin login OK")

# client register + login
r = c.post("/api/auth/register", json={"full_name": "Ravi Kumar", "email": "ravi@test.com", "password": "ravi@123"})
assert r.status_code == 200, r.text
r = c.post("/api/auth/login", json={"email": "ravi@test.com", "password": "ravi@123"})
tok = r.json()["token"]
H = {"Authorization": f"Bearer {tok}"}
AH = {"Authorization": f"Bearer {admin_tok}"}
print("client register/login OK")

# profile update with photo
photo = io.BytesIO(b"\x89PNG\r\n\x1a\nfakepng")
r = c.put("/api/profile", headers=H,
          data={"full_name": "Ravi Kumar", "phone": "9876543210", "dob": "1995-04-12",
                "gender": "Male", "father_name": "S Kumar", "aadhaar": "123412341234",
                "address": "12 MG Road", "city": "Bengaluru", "state": "Karnataka",
                "pincode": "560001", "password": ""},
          files={"photo": ("p.png", photo, "image/png")})
assert r.status_code == 200, r.text
assert r.json()["user"]["photo_path"]
print("profile + photo OK")

# modules
mods = c.get("/api/modules").json()
assert len(mods) == 3, mods
print("modules OK:", [m["code"] for m in mods])

# apply for new PAN with documents (aadhaar + photo required)
import json as _json
files = {
    "aadhaar": ("aadhaar.png", io.BytesIO(b"\x89PNG\r\n\x1a\naad"), "image/png"),
    "photo": ("photo.jpg", io.BytesIO(b"\xff\xd8\xffpic"), "image/jpeg"),
    "bank_proof": ("bank.pdf", io.BytesIO(b"%PDF-1.4 fake"), "application/pdf"),
}
r = c.post("/api/applications", headers=H,
           data={"module_id": str(mods[0]["id"]),
                 "form_data": _json.dumps({"name": "Ravi Kumar", "dob": "1995-04-12"})},
           files=files)
assert r.status_code == 200, r.text
app_id, fee = r.json()["application_id"], r.json()["fee"]
# missing aadhaar must be rejected
r2 = c.post("/api/applications", headers=H,
            data={"module_id": str(mods[0]["id"]), "form_data": "{}"},
            files={"photo": ("p.png", io.BytesIO(b"x"), "image/png")})
assert r2.status_code == 400
print("application + documents OK: id", app_id, "fee", fee)

# pay with screenshot (email prints to console)
shot = io.BytesIO(b"\x89PNG\r\n\x1a\nfakeshot")
r = c.post("/api/payments", headers=H, data={"application_id": str(app_id)},
           files={"screenshot": ("s.png", shot, "image/png")})
assert r.status_code == 200, r.text
print("payment submit OK")

# duplicate payment blocked
assert c.post("/api/payments", headers=H, data={"application_id": str(app_id)},
              files={"screenshot": ("s.png", io.BytesIO(b"x"), "image/png")}).status_code == 400
print("duplicate payment blocked OK")

# client sees status
apps = c.get("/api/applications/my", headers=H).json()
assert apps[0]["payment_status"] == "pending"
print("my applications OK")

# admin: payments list + approve
pays = c.get("/api/admin/payments", headers=AH).json()
assert pays[0]["status"] == "pending" and pays[0]["screenshot"]
pid = pays[0]["id"]

# card upload before payment approval must be blocked
r = c.post(f"/api/admin/applications/{app_id}/card", headers=AH,
           files={"card": ("pan.pdf", io.BytesIO(b"%PDF card"), "application/pdf")})
assert r.status_code == 400, r.text

r = c.put(f"/api/admin/payments/{pid}/approve", headers=AH)
assert r.status_code == 200, r.text
assert c.get("/api/admin/payments", headers=AH).json()[0]["status"] == "approved"
print("admin approve OK (application -> in_process)")

# admin review detail
d = c.get(f"/api/admin/applications/{app_id}", headers=AH).json()
assert d["status"] == "in_process" and len(d["documents"]) == 3
assert d["payment"]["status"] == "approved" and d["form_data"]["name"] == "Ravi Kumar"
print("admin review detail OK")

# admin sends correction message -> client sees it and re-uploads
r = c.put(f"/api/admin/applications/{app_id}/remark", headers=AH,
          json={"message": "Aadhaar image not clear - retake and upload again"})
assert r.status_code == 200, r.text
my = c.get("/api/applications/my", headers=H).json()[0]
assert my["status"] == "needs_correction" and "not clear" in my["remarks"]
r = c.post(f"/api/applications/{app_id}/reupload", headers=H,
           files={"aadhaar": ("aadhaar2.png", io.BytesIO(b"\x89PNGv2"), "image/png")})
assert r.status_code == 200, r.text
assert c.get("/api/applications/my", headers=H).json()[0]["status"] == "in_process"
print("correction + re-upload OK")

# admin uploads final card -> completed, client can download
r = c.post(f"/api/admin/applications/{app_id}/card", headers=AH,
           files={"card": ("pan_card.pdf", io.BytesIO(b"%PDF the card"), "application/pdf")})
assert r.status_code == 200, r.text
my = c.get("/api/applications/my", headers=H).json()[0]
assert my["status"] == "completed" and my["card"]
assert c.get(my["card"]).status_code == 200
# wrong file type blocked
r = c.post(f"/api/admin/applications/{app_id}/card", headers=AH,
           files={"card": ("x.exe", io.BytesIO(b"bad"), "application/octet-stream")})
assert r.status_code == 400
print("card upload + client download OK")

# client cannot access admin routes
assert c.get("/api/admin/payments", headers=H).status_code == 403
print("role guard OK")

# admin module CRUD
r = c.post("/api/admin/modules", headers=AH,
           json={"code": "pan_reprint", "name": "PAN Reprint", "description": "x", "fee": 50, "active": True})
assert r.status_code == 200, r.text
mid = [m for m in c.get("/api/admin/modules", headers=AH).json() if m["code"] == "pan_reprint"][0]["id"]
r = c.put(f"/api/admin/modules/{mid}", headers=AH,
          json={"code": "pan_reprint", "name": "PAN Reprint", "description": "y", "fee": 60, "active": False})
assert r.status_code == 200
assert c.delete(f"/api/admin/modules/{mid}", headers=AH).status_code == 200
print("module CRUD OK")

# admin stats + profile/password change
s = c.get("/api/admin/stats", headers=AH).json()
assert s["clients"] == 1 and s["approved_amount"] == fee
assert c.get("/api/admin/applications", headers=AH).status_code == 200
r = c.put("/api/profile", headers=AH, data={"full_name": "Super Admin", "password": "newpass@1"})
assert r.status_code == 200
assert c.post("/api/auth/login", json={"email": "admin@gmail.com", "password": "newpass@1"}).status_code == 200
print("stats + admin profile OK")

print("\nALL TESTS PASSED")
