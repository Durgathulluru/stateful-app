# Stateful Notes App on AWS (Golden AMI + ALB + ASG + Cognito)

## Repository Structure

```text
stateful-notes-app/
├── static/
│   ├── css/
│   │   └── style.css
│   └── js/
│       └── app.js
├── systemd/
│   └── stateful-notes.service
├── templates/
│   └── index.html
├── app.py
├── README.md
└── requirements.txt
```

---

## Step-by-Step Implementation

### 1. Create the application files

1. **app.py**
   - Flask application logic
   - Routes: `/`, `/save`, `/logout`, `/health`
   - Local storage path: `/opt/stateful-notes/notes.json`

2. **templates/index.html**
   - UI for notes application
   - Displays:
     - User
     - Instance ID
     - Availability Zone
     - Notes

3. **static/css/style.css**
   - Application styling

4. **static/js/app.js**
   - Client-side logic (clear/reset editor)

5. **requirements.txt**
   ```text
   flask
   gunicorn
   ```

6. **systemd/stateful-notes.service**
   - Runs the app using Gunicorn

---

### 2. Push code to GitHub

```bash
git init
git add .
git commit -m "Initial commit"
git branch -M main
git remote add origin <repo-url>
git push -u origin main
```

---

### 3. Launch EC2 for Golden AMI

- Amazon Linux 2023
- Open ports:
  - 22 (SSH)
  - 5000 (testing)

---

### 4. Install dependencies

```bash
sudo dnf update -y
sudo dnf install -y python3 python3-pip git
python3 -m pip install --upgrade pip
```

---

### 5. Copy application

```bash
sudo mkdir -p /opt/stateful-notes-app
sudo mkdir -p /opt/stateful-notes
sudo chown -R ec2-user:ec2-user /opt/stateful-notes-app
sudo chown -R ec2-user:ec2-user /opt/stateful-notes
```

```bash
scp -r stateful-notes-app/* ec2-user@<ip>:/opt/stateful-notes-app/
```

```bash
cd /opt/stateful-notes-app
pip3 install -r requirements.txt
```

---

### 6. Test application

```bash
export STATEFUL_DATA_DIR=/opt/stateful-notes
python3 app.py
```

Access:

```
http://<ec2-ip>:5000
```

Verify:

```bash
cat /opt/stateful-notes/notes.json
```

---

### 7. Configure systemd

```bash
sudo cp /opt/stateful-notes-app/systemd/stateful-notes.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable stateful-notes
sudo systemctl start stateful-notes
```

```bash
sudo systemctl status stateful-notes
curl http://127.0.0.1:5000/health
```

---

### 8. Reboot test

```bash
sudo reboot
```

Verify:

```bash
sudo systemctl status stateful-notes
curl http://127.0.0.1:5000/health
```

---

### 9. Clean data

```bash
sudo rm -f /opt/stateful-notes/notes.json
sudo systemctl restart stateful-notes
```

---

### 10. Create Golden AMI

- EC2 → Actions → Create Image
- Includes:
  - Flask app
  - Gunicorn
  - systemd service
  - dependencies

---

### 11. Launch Template

- Use Golden AMI
- Add security groups

---

### 12. Target Group

- HTTP:5000
- Health check: `/health`

---

### 13. Application Load Balancer

- Internet-facing
- HTTPS (443)
- Attach ACM certificate
- Forward to target group

---

### 14. Cognito Setup

- User Pool + App Client
- Callback:
  - `https://statefull.<Domain_Name>/oauth2/idpresponse`
- Logout:
  - `https://statefull.<Domain_Name>`

---

### 15. Auto Scaling Group

- Multi-AZ (1a, 1b)
- Min: 2, Desired: 2
- Attach target group

---

### 16. Route 53

- Create A record → ALB

---

### 17. Validation

- Open app
- Login via Cognito
- Verify routing

---

### 18. Demo Behavior

- Notes stored per instance:

```bash
cat /opt/stateful-notes/notes.json
```

- Without sticky sessions:
  - Data inconsistency

- With sticky sessions:
  - Consistent experience

---

## Key Takeaway

Stateful applications using local storage do not scale reliably behind load balancers. Use shared storage like DynamoDB, RDS, or EFS to build stateless architectures.
