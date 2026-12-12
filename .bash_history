npm run
/home/antigravity
ls -la
smart-gestion
cd ~/smart-gestion && ls -la
find frontend -maxdepth 3 -name package.json
cat frontend/package.json
cd ~/smart-gestion/frontend && npm run dev -- --host 0.0.0.0
cd ~/smart-gestion/frontend && npm run build
curl -I http://localhost:5174
cd ~/smart-gestion/frontend
npm run dev -- --host 0.0.0.0 --port 5174
cd ~/smart-gestion
cd frontend && npm run dev -- --host 0.0.0.0 --port 5174
cd ~/smart-gestion/frontend
npm run dev -- --host 0.0.0.0 --port 5173
cd ~/smart-gestion/frontend
ss -ltnp | grep -E '5173|5174'
pwd
zip -r smart-gestion.zip smart-gestion
