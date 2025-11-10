#!/usr/bin/env python3
"""Flask app demonstrating calling the warehouse DLL via ctypes.
If the DLL is not available, the app uses an in-memory Python mock so you can develop the frontend.
Endpoints:
- POST /create -> creates a warehouse instance (returns id)
- POST /addstack -> {id, productId, productName}
- POST /push -> {id, batchId, productName, supplier, unitPrice}
- POST /pop -> {id} -> returns popped item or error
- GET  /status -> {id} -> returns basic stats
"""
from flask import Flask, request, jsonify
import ctypes
import os
import sys
from ctypes import c_int, c_char_p, c_double, Structure

app = Flask(__name__)

DLL_PATH = os.path.join(os.path.dirname(__file__), '..', 'c_core', 'warehouse.dll')
use_dll = os.path.exists(DLL_PATH)

class InventoryItem(Structure):
    _fields_ = [
        ('batchId', ctypes.c_char * 50),
        ('productName', ctypes.c_char * 256),
        ('supplier', ctypes.c_char * 256),
        ('addedTime', ctypes.c_char * 100),
        ('unitPrice', c_double),
    ]

lib = None
if use_dll:
    try:
        lib = ctypes.CDLL(DLL_PATH)
        lib.warehouse_create.restype = ctypes.c_void_p
        lib.warehouse_free.argtypes = [ctypes.c_void_p]
        lib.warehouse_addProductStack.argtypes = [ctypes.c_void_p, c_int, c_char_p]
        lib.warehouse_pushToCurrentStack.argtypes = [ctypes.c_void_p, ctypes.POINTER(InventoryItem)]
        lib.warehouse_popFromCurrentStack.argtypes = [ctypes.c_void_p, ctypes.POINTER(InventoryItem)]
        lib.warehouse_popFromCurrentStack.restype = c_int
        lib.warehouse_getTotalProducts.argtypes = [ctypes.c_void_p]
        lib.warehouse_getTotalProducts.restype = c_int
        print('Loaded DLL:', DLL_PATH)
    except Exception as e:
        print('Failed to load DLL:', e)
        use_dll = False

# Simple Python mock if DLL not available
_mock_store = {}

def mock_create():
    wid = len(_mock_store) + 1
    _mock_store[wid] = {'stacks': [], 'current': None}
    return wid

def mock_addstack(wid, productId, productName):
    s = {'productId': productId, 'productName': productName, 'items': []}
    _mock_store[wid]['stacks'].append(s)
    _mock_store[wid]['current'] = s
    return 1

def mock_push(wid, item):
    cur = _mock_store[wid]['current']
    if not cur: return 0
    cur['items'].append({'batchId': item['batchId'], 'productName': item['productName'], 'supplier': item['supplier'], 'unitPrice': item['unitPrice']})
    return 1

def mock_pop(wid):
    cur = _mock_store[wid]['current']
    if not cur or not cur['items']: return None
    return cur['items'].pop()

@app.route('/create', methods=['POST'])
def create():
    if use_dll and lib:
        wptr = lib.warehouse_create()
        return jsonify({'ptr': int(wptr)})
    else:
        wid = mock_create()
        return jsonify({'mock_id': wid})

@app.route('/addstack', methods=['POST'])
def addstack():
    body = request.json
    if use_dll and lib:
        wptr = ctypes.c_void_p(body['ptr'])
        productId = int(body['productId'])
        pname = body['productName'].encode('utf-8')
        res = lib.warehouse_addProductStack(wptr, productId, pname)
        return jsonify({'res': bool(res)})
    else:
        wid = body.get('mock_id')
        res = mock_addstack(wid, body['productId'], body['productName'])
        return jsonify({'res': bool(res)})

@app.route('/push', methods=['POST'])
def push():
    body = request.json
    if use_dll and lib:
        wptr = ctypes.c_void_p(body['ptr'])
        item = InventoryItem()
        item.batchId = body.get('batchId','').encode('utf-8')
        item.productName = body.get('productName','').encode('utf-8')
        item.supplier = body.get('supplier','').encode('utf-8')
        item.unitPrice = float(body.get('unitPrice',0.0))
        res = lib.warehouse_pushToCurrentStack(wptr, ctypes.byref(item))
        return jsonify({'res': bool(res)})
    else:
        wid = body.get('mock_id')
        item = {'batchId': body.get('batchId'), 'productName': body.get('productName'), 'supplier': body.get('supplier'), 'unitPrice': float(body.get('unitPrice',0.0))}
        res = mock_push(wid, item)
        return jsonify({'res': bool(res)})

@app.route('/pop', methods=['POST'])
def pop():
    body = request.json
    if use_dll and lib:
        wptr = ctypes.c_void_p(body['ptr'])
        out = InventoryItem()
        ok = lib.warehouse_popFromCurrentStack(wptr, ctypes.byref(out))
        if ok:
            return jsonify({'batchId': out.batchId.decode('utf-8'), 'productName': out.productName.decode('utf-8'), 'supplier': out.supplier.decode('utf-8'), 'unitPrice': out.unitPrice})
        else:
            return jsonify({'error': 'empty'}), 400
    else:
        wid = body.get('mock_id')
        it = mock_pop(wid)
        if not it:
            return jsonify({'error':'empty'}), 400
        return jsonify(it)

@app.route('/status', methods=['GET'])
def status():
    wid = request.args.get('mock_id') or request.args.get('ptr')
    if use_dll and lib and request.args.get('ptr'):
        wptr = ctypes.c_void_p(int(request.args.get('ptr')))
        total = lib.warehouse_getTotalProducts(wptr)
        return jsonify({'totalProducts': total})
    elif wid:
        wid = int(wid)
        st = _mock_store.get(wid)
        if not st: return jsonify({'error':'unknown id'}), 400
        return jsonify({'totalProducts': len(st['stacks']), 'currentStackSize': len(st['current']['items']) if st['current'] else 0})
    else:
        return jsonify({'error':'missing id'}), 400

if __name__ == '__main__':
    app.run(port=5000, debug=True)
