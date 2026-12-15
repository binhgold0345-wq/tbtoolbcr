import os, json, sqlite3, time
from flask import Flask, jsonify, request, render_template

BASE=os.path.dirname(os.path.abspath(__file__))
DB=os.path.join(BASE,'data','history.sqlite3')
SEED=os.path.join(BASE,'data','seed_tables.json')
app=Flask(__name__)

def db():
    os.makedirs(os.path.dirname(DB),exist_ok=True)
    con=sqlite3.connect(DB); con.row_factory=sqlite3.Row
    con.execute('CREATE TABLE IF NOT EXISTS tables (table_id TEXT PRIMARY KEY, shoe_id TEXT DEFAULT "", status TEXT DEFAULT "active")')
    con.execute('CREATE TABLE IF NOT EXISTS results (id INTEGER PRIMARY KEY AUTOINCREMENT, table_id TEXT NOT NULL, result TEXT NOT NULL CHECK(result IN ("P","B","T")), created_at INTEGER NOT NULL)')
    con.commit(); return con

def init_db():
    con=db()
    count=con.execute('SELECT COUNT(*) FROM tables').fetchone()[0]
    if count==0 and os.path.exists(SEED):
        with open(SEED,encoding='utf-8') as f: seed=json.load(f)
        for item in seed:
            tid=str(item.get('table','')).strip()
            if not tid: continue
            con.execute('INSERT OR IGNORE INTO tables(table_id,shoe_id,status) VALUES(?,?,?)',(tid,str(item.get('shoeId','')),str(item.get('status','active'))))
            for ch in str(item.get('result','')).upper():
                if ch in 'PBT': con.execute('INSERT INTO results(table_id,result,created_at) VALUES(?,?,?)',(tid,ch,int(time.time())))
        con.commit()
    con.close()

def get_rows(con, table_id):
    return con.execute('SELECT result,created_at FROM results WHERE table_id=? ORDER BY id',(table_id,)).fetchall()

@app.get('/')
def home(): return render_template('index.html')

@app.get('/health')
def health():
    con=db(); n=con.execute('SELECT COUNT(*) FROM tables').fetchone()[0]; con.close()
    return jsonify(status='ok',cached_tables=n,uptime=int(time.time()-START),database='sqlite')

@app.get('/tables')
def tables():
    con=db(); items=[]
    for t in con.execute('SELECT table_id,shoe_id,status FROM tables ORDER BY table_id'):
        rows=get_rows(con,t['table_id']); seq=''.join(x['result'] for x in rows)
        items.append({'table':t['table_id'],'shoeId':t['shoe_id'],'status':t['status'],'result':seq,'length':len(seq),'round':str(len(seq)+1)})
    con.close(); return jsonify(success=True,source='database',count=len(items),data=items)

@app.get('/api/thongke')
def thongke():
    con=db(); out=[]
    for t in con.execute('SELECT table_id FROM tables ORDER BY table_id'):
        tid=t['table_id']; rows=get_rows(con,tid); seq=[x['result'] for x in rows]
        out.append({'table':tid,'total':len(seq),'countP':seq.count('P'),'countB':seq.count('B'),'countT':seq.count('T'),'hands':[{'van':i+1,'ket_qua':{'P':'PLAYER','B':'BANKER','T':'TIE'}[v],'ket_qua_code':v} for i,v in enumerate(seq)],'frequency':{v:(round(seq.count(v)*100/len(seq),2) if seq else 0) for v in 'PBT'}})
    con.close(); return jsonify(success=True,source='database',count=len(out),data=out)

@app.get('/api/history')
def history():
    tid=request.args.get('table','').strip()
    if not tid: return jsonify(success=False,error='Thiếu tham số table'),400
    con=db(); exists=con.execute('SELECT 1 FROM tables WHERE table_id=?',(tid,)).fetchone()
    if not exists: con.close(); return jsonify(success=False,error='Không tìm thấy bàn'),404
    rows=get_rows(con,tid); seq=[x['result'] for x in rows]; con.close()
    hands=[{'van':i+1,'ket_qua':{'P':'PLAYER','B':'BANKER','T':'TIE'}[v],'ket_qua_code':v} for i,v in enumerate(seq)]
    return jsonify(success=True,table=tid,total=len(seq),countP=seq.count('P'),countB=seq.count('B'),countT=seq.count('T'),hands=hands)

@app.post('/api/results')
def add_result():
    data=request.get_json(silent=True) or {}; tid=str(data.get('table','')).strip(); result=str(data.get('result','')).upper().strip()
    if not tid or result not in ('P','B','T'): return jsonify(success=False,error='Cần table và result là P, B hoặc T'),400
    con=db(); con.execute('INSERT OR IGNORE INTO tables(table_id) VALUES(?)',(tid,)); con.execute('INSERT INTO results(table_id,result,created_at) VALUES(?,?,?)',(tid,result,int(time.time()))); con.commit(); con.close()
    return jsonify(success=True,message='Đã lưu kết quả lịch sử',table=tid,result=result)

@app.post('/api/undo')
def undo():
    data=request.get_json(silent=True) or {}; tid=str(data.get('table','')).strip()
    if not tid: return jsonify(success=False,error='Thiếu table'),400
    con=db(); row=con.execute('SELECT id FROM results WHERE table_id=? ORDER BY id DESC LIMIT 1',(tid,)).fetchone()
    if row: con.execute('DELETE FROM results WHERE id=?',(row['id'],)); con.commit()
    con.close(); return jsonify(success=True,undone=bool(row),table=tid)

@app.delete('/api/history')
def clear_history():
    tid=request.args.get('table','').strip(); con=db()
    if tid: con.execute('DELETE FROM results WHERE table_id=?',(tid,))
    else: con.execute('DELETE FROM results')
    con.commit(); con.close(); return jsonify(success=True,message='Đã xóa lịch sử')

START=time.time(); init_db()
if __name__=='__main__': app.run(host='0.0.0.0',port=int(os.environ.get('PORT',5000)))
