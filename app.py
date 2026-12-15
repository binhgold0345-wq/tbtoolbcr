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
    con.execute('CREATE TABLE IF NOT EXISTS preds (id INTEGER PRIMARY KEY AUTOINCREMENT, table_id TEXT NOT NULL, round INTEGER NOT NULL, code TEXT NOT NULL, probP INTEGER NOT NULL, probB INTEGER NOT NULL, confidence INTEGER NOT NULL, cau_type TEXT NOT NULL, cau_len INTEGER NOT NULL, created_at INTEGER NOT NULL, actual TEXT, outcome TEXT)')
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

# ============ VONG LAP DU DOAN TU DONG ============
# Moi phien chi doan DUNG 1 lan: ban ghi luu trong bang preds, giu nguyen
# cho toi khi van do co ket qua -> cham DUNG/SAI/HOA -> sinh ban doan moi ngay
# trong cung request chua ket qua moi (co ket qua tu API la doan luon).
def refresh_predictions(con):
    for t in con.execute('SELECT table_id FROM tables ORDER BY table_id'):
        tid = t['table_id']
        seq = ''.join(x['result'] for x in get_rows(con, tid))
        L = len(seq)
        con.execute('DELETE FROM preds WHERE table_id=? AND round>?', (tid, L + 1))
        con.execute('UPDATE preds SET actual=NULL, outcome=NULL WHERE table_id=? AND round>? AND outcome IS NOT NULL', (tid, L))
        for p in con.execute('SELECT id,round,code FROM preds WHERE table_id=? AND outcome IS NULL AND round<=?', (tid, L)):
            actual = seq[p['round'] - 1]
            outcome = 'WIN' if actual == p['code'] else ('TIE' if actual == 'T' else 'LOSS')
            con.execute('UPDATE preds SET actual=?, outcome=? WHERE id=?', (actual, outcome, p['id']))
        openp = con.execute('SELECT 1 FROM preds WHERE table_id=? AND outcome IS NULL LIMIT 1', (tid,)).fetchone()
        if not openp and L >= 10:
            pr = predict_bcr(seq)
            if pr and pr['code']:
                con.execute('INSERT INTO preds(table_id,round,code,probP,probB,confidence,cau_type,cau_len,created_at)'
                            ' VALUES(?,?,?,?,?,?,?,?,?)',
                            (tid, L + 1, pr['code'], pr['probP'], pr['probB'], pr['confidence'],
                             pr['cau']['type'], pr['cau']['length'], int(time.time())))
    con.commit()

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
    con=db(); con.execute('INSERT OR IGNORE INTO tables(table_id) VALUES(?)',(tid,)); con.execute('INSERT INTO results(table_id,result,created_at) VALUES(?,?,?)',(tid,result,int(time.time()))); con.commit(); refresh_predictions(con); con.close()
    return jsonify(success=True,message='Đã lưu kết quả lịch sử',table=tid,result=result)

@app.post('/api/undo')
def undo():
    data=request.get_json(silent=True) or {}; tid=str(data.get('table','')).strip()
    if not tid: return jsonify(success=False,error='Thiếu table'),400
    con=db(); row=con.execute('SELECT id FROM results WHERE table_id=? ORDER BY id DESC LIMIT 1',(tid,)).fetchone()
    if row: con.execute('DELETE FROM results WHERE id=?',(row['id'],)); con.commit(); refresh_predictions(con)
    con.close(); return jsonify(success=True,undone=bool(row),table=tid)

@app.delete('/api/history')
def clear_history():
    tid=request.args.get('table','').strip(); con=db()
    if tid: con.execute('DELETE FROM results WHERE table_id=?',(tid,))
    else: con.execute('DELETE FROM results')
    con.commit(); refresh_predictions(con); con.close(); return jsonify(success=True,message='Đã xóa lịch sử')

# ============ ENGINE DU DOAN: port 1:1 tuat toan tu doan cua file
# ============ "DONE BCR THU CONG 60K" (N-Gram 3 + N-Gram 2 + cau lien/nhay)
def predict_bcr(seq_all):
    if len(seq_all) < 10:
        return None
    seq = [c for c in seq_all if c in "PB"]
    if not seq:
        return None
    p = 0.0
    b = 0.0
    last3 = seq[-3:]
    last2 = seq[-2:]
    for i in range(len(seq) - 3):
        if seq[i:i + 3] == last3:
            n = seq[i + 3]
            if n == "P": p += 3
            elif n == "B": b += 3
    for i in range(len(seq) - 2):
        if seq[i:i + 2] == last2:
            n = seq[i + 2]
            if n == "P": p += 1.5
            elif n == "B": b += 1.5
    last = seq[-1]
    prev = seq[-2] if len(seq) >= 2 else None
    if last == prev:
        if last == "P": p += 2
        else: b += 2
    else:
        if last == "P": b += 2
        else: p += 2
    tot = p + b
    if tot > 0:
        pp = int(p / tot * 100 + 0.5)
        pb = 100 - pp
    else:
        pp = 55 if last == "P" else 45
        pb = 100 - pp
    if pp > pb: pred = "P"
    elif pb > pp: pred = "B"
    else: pred = None
    run = 1
    for i in range(len(seq) - 2, -1, -1):
        if seq[i] == last: run += 1
        else: break
    if run >= 2:
        cau = {"type": "DAI", "length": run}
    else:
        alt = 1
        for i in range(len(seq) - 2, -1, -1):
            if seq[i] != seq[i + 1]: alt += 1
            else: break
        cau = {"type": "NHAY", "length": alt} if alt >= 3 else {"type": "HON_HOP", "length": 1}
    return {"du_doan": ({"P": "PLAYER", "B": "BANKER"}[pred] if pred else None),
            "code": pred, "probP": pp, "probB": pb,
            "confidence": max(pp, pb) if pred else 50, "cau": cau}


@app.get('/api/dudoan')
def dudoan():
    con = db()
    refresh_predictions(con)
    out = []
    for t in con.execute('SELECT table_id,shoe_id,status FROM tables ORDER BY table_id'):
        tid = t['table_id']
        seq = ''.join(x['result'] for x in get_rows(con, tid))
        L = len(seq)
        p = con.execute('SELECT * FROM preds WHERE table_id=? AND outcome IS NULL ORDER BY round DESC LIMIT 1', (tid,)).fetchone()
        s = con.execute('SELECT SUM(outcome="WIN") w, SUM(outcome="LOSS") l, SUM(outcome="TIE") t FROM preds WHERE table_id=? AND outcome IS NOT NULL', (tid,)).fetchone()
        win, loss, tie = (s['w'] or 0), (s['l'] or 0), (s['t'] or 0)
        ev = win + loss
        stats = {'win': win, 'loss': loss, 'tie': tie, 'evaluated': ev,
                 'acc': round(100.0 * win / ev, 2) if ev else 0}
        if p:
            pr = {'du_doan': {'P': 'PLAYER', 'B': 'BANKER'}[p['code']], 'code': p['code'],
                  'probP': p['probP'], 'probB': p['probB'], 'confidence': p['confidence'],
                  'cau': {'type': p['cau_type'], 'length': p['cau_len']}, 'locked_round': p['round']}
        else:
            pr = predict_bcr(seq)
            if not pr:
                continue
        out.append({'table': tid, 'shoeId': t['shoe_id'], 'result': seq,
                    'round': str(L + 1), 'history_length': L, **pr, **stats})
    con.close()
    return jsonify(success=True, source='database', engine='BCR_THU_CONG_60K',
                   count=len(out), data=out)


@app.get('/api/predlog')
def predlog():
    tid = request.args.get('table', '').strip()
    try:
        lim = max(1, min(int(request.args.get('limit', '50') or 50), 500))
    except ValueError:
        lim = 50
    con = db()
    refresh_predictions(con)
    q = 'SELECT * FROM preds WHERE outcome IS NOT NULL'
    args = []
    if tid:
        q += ' AND table_id=?'
        args.append(tid)
    q += ' ORDER BY id DESC LIMIT ?'
    args.append(lim)
    rows = con.execute(q, args).fetchall()
    data = [{'table': r['table_id'], 'round': r['round'],
             'du_doan': {'P': 'PLAYER', 'B': 'BANKER'}[r['code']], 'code': r['code'],
             'probP': r['probP'], 'probB': r['probB'], 'confidence': r['confidence'],
             'cau': {'type': r['cau_type'], 'length': r['cau_len']},
             'actual': r['actual'], 'outcome': r['outcome'], 'created_at': r['created_at']}
            for r in rows]
    sq = 'SELECT SUM(outcome="WIN") w, SUM(outcome="LOSS") l, SUM(outcome="TIE") t FROM preds WHERE outcome IS NOT NULL'
    sargs = []
    if tid:
        sq += ' AND table_id=?'
        sargs.append(tid)
    s = con.execute(sq, sargs).fetchone()
    win, loss, tie = (s['w'] or 0), (s['l'] or 0), (s['t'] or 0)
    ev = win + loss
    con.close()
    return jsonify(success=True, count=len(data), data=data,
                   summary={'total': win + loss + tie, 'win': win, 'loss': loss, 'tie': tie,
                            'evaluated': ev, 'acc': round(100.0 * win / ev, 2) if ev else 0})


START=time.time(); init_db()
if __name__=='__main__': app.run(host='0.0.0.0',port=int(os.environ.get('PORT',5000)))
