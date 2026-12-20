# Triển khai TestTap trên Oracle Cloud (OCI)

## 1. Kiến trúc và giới hạn chi phí (`$0/tháng`)

- **Tenancy**: `tranvantri2000` | **Home Region**: `ap-singapore-1` (`jfDe:AP-SINGAPORE-1-AD-1`).
- **Tài khoản**: đã nâng Pay-As-You-Go để mở khóa capacity ARM A1 tại Singapore, nhưng khóa cứng mức `$0/tháng` trực tiếp trên OCI Control Plane:
  - **Monthly Budget (`testtap-zero-cost-guard`)**: `$1.00/tháng`, gửi cảnh báo ngay khi Actual ≥ `$0.01` hoặc Forecast ≥ `$1.00`.
  - **Compartment Quota (`testtap-always-free-cap`)**: 15 statements đang `ACTIVE` (`zero mysql`, `zero database`, `zero container-engine`, chỉ mở ARM A1 ≤ 4 OCPU / 24 GB RAM và Block Storage ≤ 200 GB).
- **Mạng & 2 VM tách biệt (`2 OCPU / 12 GB RAM / 100 GB` = 50% quỹ Always Free)**:
  - **VM App (`testtap-app-prod`, Public Subnet)**: `1 OCPU / 6 GB RAM / 50 GB boot` — chạy `deploy/compose.app.yml` (`caddy`, `api`, `expiry-worker`, `migrate`).
  - **VM DB (`testtap-db-prod`, Private Subnet — 0 Public IP)**: `1 OCPU / 6 GB RAM / 50 GB boot` — chạy độc lập `deploy/compose.db.yml` (`mysql:8.0`).
  - **Bảo mật mạng**: `NSG DB` chặn 100% inbound từ Internet, chỉ cho phép TCP `3306` và SSH ProxyJump TCP `22` từ `NSG App`. Không dùng NAT Gateway trả phí; dùng **Service Gateway (`$0`)** để đẩy backup mã hóa từ Private Subnet lên OCI Object Storage.

## 2. Hạ tầng Terraform & công cụ vận hành local

- `infra/oracle/terraform/bootstrap/tranvantri2000/`: state cấp Tenancy (Budget `$1` + 15 Compartment Quotas).
- `infra/oracle/terraform/modules/{network-edge,app-host}/`: 2 module tái sử dụng (VCN/IGW/Public+Private Subnet/Service Gateway/NSGs và VM ARM A1).
- `infra/oracle/terraform/deployments/testtap/prod/`: ghép `network-edge` + `app_host` + `db_host`.
- Công cụ vận hành local (chạy trong venv cô lập `artifacts/oracle/cli-venv/`, không commit credentials):
  - `./artifacts/oracle/cli-venv/bin/python infra/oracle/oci_ops.py audit` — kiểm tra tuân thủ Always Free `$0`.
  - `./artifacts/oracle/cli-venv/bin/python infra/oracle/oci_ops.py capacity` — kiểm tra slot ARM A1 tại Singapore.
  - `./infra/oracle/killswitch.sh {status|off|on}` — cầu dao ngắt/mở Internet Gateway khẩn cấp (egress = 0, giữ nguyên 2 VM & MySQL).

## 3. Triển khai ứng dụng (Docker Compose + GitHub Actions CD)

- **Image chung**: `Dockerfile` (multi-stage Python 3.12 + `uv`, user non-root `testtap`) dùng cho `api`, `expiry-worker` và `migrate`.
- **Tách vòng đời DB và App**:
  - `VM DB` khởi tạo 1 lần bằng `deploy/compose.db.yml` + `deploy/.env.db` (`chmod 600`), không bị restart khi deploy bản mới của App.
  - `VM App` chạy `deploy/compose.app.yml` + `deploy/.env.app` (`chmod 600`) + `deploy/Caddyfile`.
- **CI/CD**:
  - `.github/workflows/ci.yml`: kiểm tra FE/BE/Worker, `killswitch.sh`, `infra/oracle/tests`, `docker compose config`, `caddy validate`, `docker build`, và `terraform fmt/init/validate`.
  - `.github/workflows/deploy.yml`: build image ARM64 native trên `ubuntu-24.04-arm` → đẩy lên **GHCR** → SSH (`StrictHostKeyChecking=yes` với host key đã pin) sang `VM App` → chạy `migrate` → `docker compose up -d` → kiểm tra `http://127.0.0.1:8080/api/health/ready`.
  - **Rollback**: chạy lại `deploy.yml` với `image_tag` của bản ổn định trước đó (khi schema tương thích).

## 4. Kiểm thử nội bộ & backup

- **Kiểm thử nội bộ trước mở public**: truy cập cổng loopback `:8080` của Caddy qua SSH tunnel (`ssh -L 8080:127.0.0.1:8080 ubuntu@<APP_PUBLIC_IP>`), xác minh `/api/health/ready` kết nối thành công sang `VM DB` và `/admin/crawl` chỉ truy cập được qua tunnel.
- **Backup MySQL**: sao lưu mã hóa hằng ngày từ `VM DB` lên OCI Object Storage private bucket thông qua Service Gateway (`$0`), và diễn tập restore vào DB QA tách biệt trước khi coi là đã nghiệm thu.

## 5. Checklist nghiệm thu triển khai

- [x] Khóa cứng Budget `$1` + 15 Compartment Quotas trên OCI Tenancy `tranvantri2000`.
- [x] Chuẩn hóa Terraform 2-VM, `Dockerfile`, `deploy/compose.{app,db}.yml`, `deploy/Caddyfile`, và `ci.yml` / `deploy.yml`.
- [ ] Provision 2 VM (`testtap-app-prod` + `testtap-db-prod`) trên OCI và xác minh host key qua kênh tin cậy.
- [ ] Khởi chạy MySQL trên `VM DB`, deploy `VM App`, xác minh `/api/health/ready` và E2E guest qua SSH tunnel.
- [ ] Cấu hình backup mã hóa lên OCI Object Storage qua Service Gateway và diễn tập restore vào DB QA.
- [ ] Hoàn tất HTTPS (`api.testtap.io.vn`) và Google OAuth theo `docs/engineering/oracle-https-oauth.md`.
