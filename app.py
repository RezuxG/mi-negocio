from flask import send_file, Response, Flask, render_template, request, redirect
import sqlite3
import csv, io, datetime
app = Flask(__name__)
def db():
    con = sqlite3.connect('negocio.db')
    con.row_factory = sqlite3.Row
    return con
con = db()
con.execute('CREATE TABLE IF NOT EXISTS clientes (id INTEGER PRIMARY KEY, nombre TEXT, telefono TEXT, dni TEXT)')
con.execute('CREATE TABLE IF NOT EXISTS ventas (id INTEGER PRIMARY KEY, cliente_id INTEGER, producto TEXT, total REAL, entrega REAL, cant_cuotas INTEGER, monto_cuota REAL)')
con.execute('CREATE TABLE IF NOT EXISTS cuotas (id INTEGER PRIMARY KEY, venta_id INTEGER, nro INTEGER, vencimiento TEXT, monto REAL, recargo REAL DEFAULT 0, estado TEXT DEFAULT "pendiente")')
con.execute('CREATE TABLE IF NOT EXISTS ofertas (id INTEGER PRIMARY KEY, producto TEXT, precio_contado REAL, precio_cuotas TEXT)')
con.commit()
@app.route('/')
def inicio():
    con = db()
    hoy = datetime.date.today().isoformat()
    manana = (datetime.date.today() + datetime.timedelta(days=1)).isoformat()
    vencidas = con.execute("SELECT c.*, v.producto AS producto, v.cant_cuotas AS cant_cuotas, (SELECT COUNT(*) FROM cuotas c2 WHERE c2.venta_id=v.id AND c2.estado='pagada') AS pagadas, (SELECT COUNT(*) FROM cuotas c2 WHERE c2.venta_id=v.id AND c2.estado='pendiente') AS faltan, cl.nombre, cl.telefono FROM cuotas c JOIN ventas v ON c.venta_id=v.id JOIN clientes cl ON v.cliente_id=cl.id WHERE c.estado='pendiente' AND c.vencimiento<? ORDER BY c.vencimiento ASC", (hoy,)).fetchall()
    vencen_manana = con.execute("SELECT c.*, v.producto AS producto, v.cant_cuotas AS cant_cuotas, (SELECT COUNT(*) FROM cuotas c2 WHERE c2.venta_id=v.id AND c2.estado='pagada') AS pagadas, (SELECT COUNT(*) FROM cuotas c2 WHERE c2.venta_id=v.id AND c2.estado='pendiente') AS faltan, cl.nombre FROM cuotas c JOIN ventas v ON c.venta_id=v.id JOIN clientes cl ON v.cliente_id=cl.id WHERE c.estado='pendiente' AND c.vencimiento=?", (manana,)).fetchall()
    vencen_hoy = con.execute("SELECT c.*, v.producto AS producto, v.cant_cuotas AS cant_cuotas, (SELECT COUNT(*) FROM cuotas c2 WHERE c2.venta_id=v.id AND c2.estado='pagada') AS pagadas, (SELECT COUNT(*) FROM cuotas c2 WHERE c2.venta_id=v.id AND c2.estado='pendiente') AS faltan, cl.nombre, cl.telefono FROM cuotas c JOIN ventas v ON c.venta_id=v.id JOIN clientes cl ON v.cliente_id=cl.id WHERE c.estado='pendiente' AND c.vencimiento = ? ORDER BY c.vencimiento ASC", (hoy,)).fetchall()
    clientes = con.execute("SELECT * FROM clientes").fetchall()
    ofertas = con.execute("SELECT * FROM ofertas").fetchall()
    saldos={}
    detalle={}
    for cl in clientes:
        r=con.execute("SELECT COALESCE(SUM(c.monto),0) t FROM cuotas c JOIN ventas v ON c.venta_id=v.id WHERE v.cliente_id=? AND c.estado='pendiente'",(cl['id'],)).fetchone()
        saldos[cl['id']]=r['t']
        v=con.execute("SELECT * FROM ventas WHERE cliente_id=? ORDER BY id DESC LIMIT 1",(cl['id'],)).fetchone()
        if v:
            pagadas=con.execute("SELECT COUNT(*) c FROM cuotas WHERE venta_id=? AND estado='pagada'",(v['id'],)).fetchone()['c']
            prox=con.execute("SELECT * FROM cuotas WHERE venta_id=? AND estado='pendiente' ORDER BY vencimiento ASC LIMIT 1",(v['id'],)).fetchone()
            detalle[cl['id']]={'producto':v['producto'],'total':v['total'],'cant':v['cant_cuotas'],'monto_cuota':v['monto_cuota'],'pagadas':pagadas,'pendientes':v['cant_cuotas']-pagadas,'nro_proxima':prox['nro'] if prox else 0,'proxima':prox['vencimiento'] if prox else 'Sin cuotas pendientes','proximo_monto':prox['monto'] if prox else 0}
        else:
            detalle[cl['id']]={'producto':'Sin compra','total':0,'cant':0,'monto_cuota':0,'pagadas':0,'pendientes':0,'nro_proxima':0,'proxima':'-','proximo_monto':0}
    for _k in list(detalle.keys()):
        detalle[_k]['proximo_monto'] = detalle[_k].get('monto_cuota', 0)
    return render_template('index.html', vencidas=vencidas, vencen_manana=vencen_manana, vencen_hoy=vencen_hoy, clientes=clientes, ofertas=ofertas, saldos=saldos, detalle=detalle, total_a_cobrar=sum(saldos.values()))
@app.route('/agregar_cliente', methods=['POST'])
def agregar_cliente():
    con = db()
    con.execute("INSERT INTO clientes (nombre, telefono, dni) VALUES (?,?,?)", (request.form['nombre'], request.form['telefono'], request.form['dni']))
    con.commit()
    return redirect('/')
@app.route('/agregar_oferta', methods=['POST'])
def agregar_oferta():
    con=db(); con.execute("INSERT INTO ofertas(producto,precio_contado) VALUES(?,?)",(request.form['producto'], request.form['precio'])); con.commit(); con.close(); return redirect('/')
@app.route('/eliminar_oferta/<int:id>')
def eliminar_oferta(id):
    con=db(); con.execute('DELETE FROM ofertas WHERE id=?',(id,)); con.commit(); con.close(); return redirect('/')
@app.route('/nueva_venta', methods=['POST'])
def nueva_venta():
    con = db()
    total = float(request.form['total']); entrega = float(request.form['entrega']); cant = int(request.form['cant_cuotas'])
    monto_cuota = round((total - entrega) / cant, 2)
    cur = con.execute("INSERT INTO ventas (cliente_id, producto, total, entrega, cant_cuotas, monto_cuota) VALUES (?,?,?,?,?,?)", (request.form['cliente_id'], request.form['producto'], total, entrega, cant, monto_cuota))
    venta_id = cur.lastrowid
    primer = datetime.date.fromisoformat(request.form['primer_vencimiento'])
    for i in range(1, cant+1):
        venc = primer + datetime.timedelta(days=30*(i-1))
        monto_final = round(total - entrega - monto_cuota*(cant-1), 2) if i==cant else monto_cuota
        con.execute("INSERT INTO cuotas (venta_id, nro, vencimiento, monto) VALUES (?,?,?,?)", (venta_id, i, venc.isoformat(), monto_final))
    con.commit()
    return redirect('/')
@app.route('/agregar_cliente_viejo', methods=['POST'])
def agregar_cliente_viejo():
    con=db()
    nombre=request.form['nombre']
    telefono=request.form.get('telefono','')
    dni=request.form.get('dni','')
    producto=request.form['producto']
    total=float(request.form['total'])
    cant=int(request.form['cant_cuotas'])
    monto_cuota=float(request.form['monto_cuota'])
    pagadas=int(request.form['cuotas_pagadas'])
    proxima=datetime.date.fromisoformat(request.form['proxima_vencimiento'])
    cur=con.execute("INSERT INTO clientes (nombre, telefono, dni) VALUES (?,?,?)",(nombre, telefono, dni))
    cliente_id=cur.lastrowid
    cur2=con.execute("INSERT INTO ventas (cliente_id, producto, total, entrega, cant_cuotas, monto_cuota) VALUES (?,?,?,?,?,?)",(cliente_id, producto, total, pagadas*monto_cuota, cant, monto_cuota))
    venta_id=cur2.lastrowid
    for i in range(1, cant+1):
        venc=proxima + datetime.timedelta(days=30*(i-pagadas-1))
        estado='pagada' if i<=pagadas else 'pendiente'
        con.execute("INSERT INTO cuotas (venta_id, nro, vencimiento, monto, estado) VALUES (?,?,?,?,?)",(venta_id, i, venc.isoformat(), monto_cuota, estado))
    con.commit()
    return redirect('/')
@app.route('/pagar/<int:cuota_id>')
def pagar(cuota_id):
    con = db(); con.execute("UPDATE cuotas SET estado='pagada' WHERE id=?", (cuota_id,)); con.commit(); return redirect('/')
@app.route('/recargo/<int:cuota_id>', methods=['POST'])
def recargo(cuota_id):
    con = db(); con.execute("UPDATE cuotas SET recargo=? WHERE id=?", (request.form['recargo'], cuota_id)); con.commit(); return redirect('/')
@app.route('/eliminar_cliente/<int:cliente_id>')
def eliminar_cliente(cliente_id):
    con = db()
    con.execute("DELETE FROM cuotas WHERE venta_id IN (SELECT id FROM ventas WHERE cliente_id=?)", (cliente_id,))
    con.execute("DELETE FROM ventas WHERE cliente_id=?", (cliente_id,))
    con.execute("DELETE FROM clientes WHERE id=?", (cliente_id,))
    con.commit()
    return redirect('/')
@app.route('/pago_parcial/<int:cuota_id>', methods=['POST'])
def pago_parcial(cuota_id):
    con = sqlite3.connect('negocio.db'); con.row_factory = sqlite3.Row; pago = float(request.form['monto'])
    c = con.execute("SELECT monto, recargo FROM cuotas WHERE id=?", (cuota_id,)).fetchone()
    if c:
        nuevo = (c['monto'] or 0) + (c['recargo'] or 0) - pago
        if nuevo <= 0:
            con.execute("UPDATE cuotas SET monto=0, recargo=0, estado='pagada' WHERE id=?", (cuota_id,))
        else:
            con.execute("UPDATE cuotas SET monto=?, recargo=0 WHERE id=?", (nuevo, cuota_id))
        con.commit()
    return redirect('/')
@app.route('/exportar_excel')
def exportar_excel():
    con = sqlite3.connect('negocio.db'); con.row_factory = sqlite3.Row
    rows = con.execute("SELECT cl.nombre AS cliente, v.producto, c.nro, c.vencimiento, c.monto, c.recargo, c.estado FROM cuotas c JOIN ventas v ON c.venta_id=v.id JOIN clientes cl ON v.cliente_id=cl.id ORDER BY c.vencimiento ASC").fetchall()
    out = io.StringIO(); w = csv.writer(out, delimiter=';')
    w.writerow(['Cliente','Producto','Cuota','Vencimiento','Monto','Recargo','Estado'])
    for r in rows: w.writerow([r['cliente'], r['producto'], r['nro'], r['vencimiento'], f"{r['monto']:.2f}", f"{r['recargo']:.2f}", r['estado']])
    return Response(out.getvalue(), mimetype='text/csv', headers={'Content-Disposition':'attachment; filename=cuotas.csv'})
@app.route('/copia_seguridad')
def copia_seguridad():
    hoy_txt = datetime.date.today().strftime('%Y-%m-%d')
    return send_file('negocio.db', as_attachment=True, download_name=f'copia-negocio-{hoy_txt}.db')
if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)