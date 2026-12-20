# TestTap — Oracle Cloud (OCI) Infrastructure

> **Tenancy**: `tranvantri2000` | **Home Region**: `ap-singapore-1` (`jfDe:AP-SINGAPORE-1-AD-1`)
>
> **Domain**: `testtap.io.vn` (FE Vercel) & `api.testtap.io.vn` (BE OCI)
>
> **Nguyên tắc chi phí**: **Always Free `$0/tháng`** (chấp nhận **FAIL khi vượt ngưỡng** thay vì phát sinh phí).

---

## 1. Hard-Caps Đang Active Trên OCI (Đọc Trước Khi Debug Lỗi `QuotaExceeded`!)

Tài khoản đã nâng **Pay-As-You-Go** để mở khóa capacity ARM A1 tại Singapore, nhưng được khóa cứng bởi 2 lớp bảo vệ trực tiếp trên OCI Control Plane:

1. **Monthly Budget (`testtap-zero-cost-guard`)**: **`$1.00/tháng`** → gửi cảnh báo email ngay khi **Actual ≥ `$0.01`** hoặc **Forecast ≥ `$1.00`**.
2. **Compartment Quota (`testtap-always-free-cap`)**: **15 statements đang `ACTIVE`** (khớp 100% với `terraform/bootstrap/tranvantri2000/variables.tf`):
   - **Chặn tuyệt đối dịch vụ trả phí**: `zero mysql`, `zero database`, `zero container-engine`.
   - **Compute**: `zero compute-core` + `zero compute-memory`, **chỉ mở ARM A1** (`≤ 4 OCPU`, `≤ 24 GB RAM`).
   - **Block Storage**: `zero block-storage`, chỉ mở `total-storage-gb ≤ 200`, `volume-count ≤ 4`, `backup-count ≤ 5`.
   - **Load Balancer**: `lb-flexible-bandwidth-sum ≤ 10` Mbps, `lb-flexible-count ≤ 1`.

> **Nếu sau này tạo resource bị lỗi `QuotaExceeded` / `LimitExceeded`**: đó là **hành vi cố ý của guardrail `$0`** — kiểm tra lại cấu hình trước khi thay đổi bất kỳ quota nào.

---

## 2. Bản Đồ Thư Mục (`infra/oracle/` & `deploy/`)

| Thành phần | Vai trò |
| :--- | :--- |
| `infra/oracle/terraform/bootstrap/tranvantri2000/` | **State cấp Tenancy**: Budget `$1` + 15 Compartment Quotas (khóa trần `$0`). |
| `infra/oracle/terraform/modules/network-edge/` | **Mạng 2 tầng (`$0`)**: VCN, IGW (`killswitch`), Public Subnet, Private Subnet (0 Public IP), Service Gateway (`$0`), NSG App & NSG DB (chỉ mở `3306` từ NSG App). |
| `infra/oracle/terraform/modules/app-host/` | **Compute module tái sử dụng**: ARM `VM.Standard.A1.Flex` (10 VPU, `prevent_destroy`). |
| `infra/oracle/terraform/deployments/testtap/prod/` | **2 VM tách biệt (`2 OCPU / 12 GB / 100 GB` = 50% Always Free)**: `testtap-app-prod` (Public) + `testtap-db-prod` (Private). |
| `infra/oracle/oci_ops.py` & `killswitch.sh` | **Vận hành OCI local**: `audit` (`$0`), `capacity` (slot A1 Singapore), `killswitch off/on/status` (cắt/mở IGW), `setup-budget`. |
| `Dockerfile` & `deploy/` | **Runtime chuẩn Docker Compose**: `compose.app.yml` (`caddy` + `api` + `expiry-worker` + `migrate`), `compose.db.yml` (`mysql:8.0`), `Caddyfile`. |

---

## 3. Lệnh Vận Hành Nhanh (Dùng Venv Cô Lập `artifacts/oracle/cli-venv/`)

```bash
# Kiểm tra tuân thủ Always Free $0
./artifacts/oracle/cli-venv/bin/python infra/oracle/oci_ops.py audit

# Kiểm tra live capacity A1 tại ap-singapore-1
./artifacts/oracle/cli-venv/bin/python infra/oracle/oci_ops.py capacity

# Nút cầu dao ON/OFF cắt/mở toàn bộ internet VCN (egress = 0, giữ nguyên 2 VM & MySQL)
./infra/oracle/killswitch.sh status
./infra/oracle/killswitch.sh off
./infra/oracle/killswitch.sh on
```
