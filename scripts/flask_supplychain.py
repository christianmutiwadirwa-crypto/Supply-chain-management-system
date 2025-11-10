#!/usr/bin/env python3
import os
import ctypes
from ctypes import c_int, c_double, c_char_p, Structure
from flask import Flask, request, jsonify, send_from_directory, Response

# Resolve DLL path relative to this script (try a few common locations)
# Minor change to trigger Flask auto-reload for validation of persistence reload.
BASE_DIR = os.path.dirname(__file__)
DLL_CANDIDATES = [
    os.path.abspath(os.path.join(BASE_DIR, '..', 'supplychain', 'supplychain.dll')),
    os.path.abspath(os.path.join(BASE_DIR, '..', 'supplychain', 'x64', 'Debug', 'supplychain.dll')),
]
DLL_PATH = None
for p in DLL_CANDIDATES:
    if os.path.exists(p):
        DLL_PATH = p
        break
if not DLL_PATH:
    raise FileNotFoundError("supplychain.dll not found in expected locations: " + "; ".join(DLL_CANDIDATES))

# Point Flask to serve the frontend from dscomment/web
WEB_ROOT = os.path.abspath(os.path.join(BASE_DIR, '..', 'dscomment', 'web'))
ASSETS_DIR = os.path.abspath(os.path.join(BASE_DIR, '..', 'dscomment', 'assets'))
DATA_DIR = os.path.join(WEB_ROOT, 'data')
os.makedirs(DATA_DIR, exist_ok=True)
QUEUE_FILE = os.path.join(DATA_DIR, 'order_queue.txt')
WAREHOUSE_INDEX_FILE = os.path.join(DATA_DIR, 'warehouse_linked_stacks.txt')
app = Flask(__name__, static_folder=WEB_ROOT, static_url_path='')
# Ensure JSON encoder doesn't sort keys (prevents str/int key comparison issues)
app.config['JSON_SORT_KEYS'] = False
try:
    app.json.sort_keys = False
except Exception:
    pass

# ctypes definitions matching supplychain/queue.c and warehouse.c
MAX_STRING = 256

class Order(Structure):
    _fields_ = [
        ("orderId", c_int),
        ("customerName", ctypes.c_char * MAX_STRING),
        ("productName", ctypes.c_char * MAX_STRING),
        ("quantity", c_int),
        ("totalAmount", c_double),
        ("status", ctypes.c_char * 50),
        ("orderTime", ctypes.c_char * 100),
        ("priority", c_int),
    ]

class InventoryItem(Structure):
    _fields_ = [
        ("batchId", ctypes.c_char * 50),
        ("productName", ctypes.c_char * MAX_STRING),
        ("supplier", ctypes.c_char * MAX_STRING),
        ("addedTime", ctypes.c_char * 100),
        ("unitPrice", c_double),
    ]

# Mirror of the C Warehouse layout so we can read/set the current stack pointer.
class WarehouseC(Structure):
    _fields_ = [
        ("head", ctypes.c_void_p),
        ("tail", ctypes.c_void_p),
        ("current", ctypes.c_void_p),
        ("totalProducts", c_int),
    ]

# Ensure the DLL directory is on the search path for dependent DLLs
try:
    os.add_dll_directory(os.path.dirname(DLL_PATH))  # Python 3.8+
except Exception:
    pass

try:
    lib = ctypes.CDLL(DLL_PATH)
except OSError as e:
    raise OSError(f"Failed to load DLL at {DLL_PATH}. This often means a missing MSVC runtime or bitness mismatch. Install 'Microsoft Visual C++ Redistributable (x64)' or rebuild the DLL in Release x64. Original error: {e}")

# Basic health check and index route
@app.get('/health')
def health():
    return jsonify({ 'status': 'ok', 'dll': DLL_PATH })

@app.get('/')
def root_index():
    # Serve frontend index.html from dscomment/web
    return app.send_static_file('index.html')

# Serve assets directory if it exists (images, etc.)
@app.get('/assets/<path:filename>')
def serve_assets(filename):
    try:
        return send_from_directory(ASSETS_DIR, filename)
    except Exception:
        return jsonify({'error': 'asset-not-found'}), 404

# Queue signatures
lib.createQueue.restype = ctypes.c_void_p
lib.freeQueueLib.argtypes = [ctypes.c_void_p]
lib.isEmpty.argtypes = [ctypes.c_void_p]
lib.isEmpty.restype = c_int
lib.enqueue.argtypes = [ctypes.c_void_p, Order]
lib.enqueue.restype = c_int
lib.dequeue.argtypes = [ctypes.c_void_p]
lib.dequeue.restype = Order
lib.createOrder.argtypes = [c_int, c_char_p, c_char_p, c_int, c_double, c_int]
lib.createOrder.restype = Order
lib.saveQueueToFile.argtypes = [ctypes.c_void_p, c_char_p]
lib.saveQueueToFile.restype = None
lib.loadQueueFromFile.argtypes = [ctypes.c_void_p, c_char_p]
lib.loadQueueFromFile.restype = None

# Warehouse signatures
lib.createWarehouse.restype = ctypes.c_void_p
lib.freeWarehouseLib.argtypes = [ctypes.c_void_p]
lib.addProductStack.argtypes = [ctypes.c_void_p, c_int, c_char_p]
lib.addProductStack.restype = c_int
lib.createItem.argtypes = [c_char_p, c_char_p, c_char_p, c_double]
lib.createItem.restype = InventoryItem
lib.pushToCurrentStack.argtypes = [ctypes.c_void_p, InventoryItem]
lib.pushToCurrentStack.restype = c_int
lib.popFromCurrentStack.argtypes = [ctypes.c_void_p]
lib.popFromCurrentStack.restype = InventoryItem
lib.navigateToHead.argtypes = [ctypes.c_void_p]
lib.navigateToNext.argtypes = [ctypes.c_void_p]
lib.navigateToPrev.argtypes = [ctypes.c_void_p]
lib.navigateToTail.argtypes = [ctypes.c_void_p]
lib.findStackByProductId.argtypes = [ctypes.c_void_p, c_int]
lib.findStackByProductId.restype = ctypes.c_void_p

# Single shared instances for demo; for multi-tenant you'd manage one per session/user
QUEUE = lib.createQueue()
WAREHOUSE = lib.createWarehouse()
# Python-side indices to enrich snapshots (names, pointer mapping)
PRODUCT_NAMES = {}  # productId -> name
STACK_PTR_BY_ID = {}  # productId -> c_void_p address

def _persist_queue():
    try:
        lib.saveQueueToFile(QUEUE, QUEUE_FILE.encode('utf-8'))
    except Exception:
        pass

def _save_warehouse_to_files():
    """Write warehouse snapshot to index + per-stack files."""
    # Build index lines in actual linked-list order if possible
    lines = []
    try:
        order = _get_chain_order()
    except Exception:
        order = []
    # Map for quick node index lookup (1-based)
    node_index_by_pid = {}
    if order:
        for idx, pid in enumerate(order, start=1):
            name = PRODUCT_NAMES.get(pid, str(pid))
            node_index_by_pid[int(pid)] = idx
            # New format with explicit node numbering (1-based)
            lines.append(f"NODE:{idx}|PID:{int(pid)}|{name}")
    else:
        # Fallback to insertion order
        for idx, (pid, name) in enumerate(PRODUCT_NAMES.items(), start=1):
            node_index_by_pid[int(pid)] = idx
            lines.append(f"NODE:{idx}|PID:{int(pid)}|{name}")
    with open(WAREHOUSE_INDEX_FILE, 'w', encoding='utf-8') as f:
        f.write("\n".join(lines))

    # Per-stack files
    for pid, name in PRODUCT_NAMES.items():
        try:
            if not _set_current_stack(int(pid)):
                print(f"[persist] skip pid={pid} (cannot select stack)")
                continue
            items = []
            temp = []
            while True:
                it = lib.popFromCurrentStack(WAREHOUSE)
                # Safely check for empty sentinel without indexing to avoid IndexError on some Python/ctypes versions
                b0 = bytes(it.batchId)[:1]
                p0 = bytes(it.productName)[:1]
                if (not b0 or b0 == b"\x00") and (not p0 or p0 == b"\x00"):
                    break
                d = {
                    'batchId': it.batchId.decode('utf-8', 'ignore'),
                    'productName': it.productName.decode('utf-8', 'ignore'),
                    'supplier': it.supplier.decode('utf-8', 'ignore'),
                    'addedTime': it.addedTime.decode('utf-8', 'ignore'),
                    'unitPrice': it.unitPrice,
                }
                items.append(d)
                temp.append(it)
            # Restore stack
            for it in reversed(temp):
                lib.pushToCurrentStack(WAREHOUSE, it)
            path = os.path.join(DATA_DIR, f"stack_{int(pid)}.txt")
            with open(path, 'w', encoding='utf-8') as f:
                # Write a header so humans can see node numbering consistently
                idx = node_index_by_pid.get(int(pid)) or 0
                try:
                    f.write(f"STACK_NODE:{idx}|PID:{int(pid)}|NAME:{name}\n")
                except Exception:
                    pass
                for it in reversed(items):
                    f.write(f"ITEM:{it['batchId']}|{it['productName']}|1|{it['supplier']}|{it['addedTime']}|{it['unitPrice']}\n")
            print(f"[persist] wrote {len(items)} items to {path}")
        except Exception as e:
            print(f"[persist] error writing stack for pid={pid}: {e}")

def _delete_warehouse_files():
    """Remove warehouse persistence files from DATA_DIR."""
    try:
        # Remove per-stack files
        for name in os.listdir(DATA_DIR):
            if name.startswith('stack_') and name.endswith('.txt'):
                try:
                    os.remove(os.path.join(DATA_DIR, name))
                except Exception:
                    pass
        # Remove index file
        if os.path.exists(WAREHOUSE_INDEX_FILE):
            try:
                os.remove(WAREHOUSE_INDEX_FILE)
            except Exception:
                pass
    except Exception:
        pass

def _find_product_id_by_name(product_name: str):
    """Return productId matching the given product_name from PRODUCT_NAMES (case-insensitive exact match)."""
    if not product_name:
        return None
    try:
        target = product_name.strip().lower()
        for pid, name in PRODUCT_NAMES.items():
            if isinstance(name, str) and name.strip().lower() == target:
                return int(pid)
    except Exception:
        pass
    return None

def _load_warehouse_from_files():
    """Load warehouse from index + per-stack files. Rebuild PRODUCT_NAMES and STACK_PTR_BY_ID."""
    PRODUCT_NAMES.clear()
    STACK_PTR_BY_ID.clear()
    if not os.path.exists(WAREHOUSE_INDEX_FILE):
        return
    try:
        with open(WAREHOUSE_INDEX_FILE, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                if line.startswith('STACK_NODE:'):
                    # Legacy format: STACK_NODE:productId|productName
                    parts = line.split('|')
                    pid_part = parts[0]
                    name = parts[1] if len(parts) > 1 else ''
                    pid = int(pid_part.split(':')[1])
                elif line.startswith('NODE:'):
                    # New format: NODE:<index>|PID:<pid>|<name>
                    parts = line.split('|')
                    pid = None
                    name = ''
                    if len(parts) >= 3:
                        # parts[1] like 'PID:10'
                        pid_token = parts[1].split(':')
                        if len(pid_token) > 1 and pid_token[1].strip().isdigit():
                            pid = int(pid_token[1])
                        name = parts[2]
                    if pid is None:
                        # Try best-effort fallback
                        continue
                else:
                    # Unknown line format; skip
                    continue
                
                # Ensure stack exists (this should run for both legacy and new formats)
                lib.addProductStack(WAREHOUSE, pid, name.encode('utf-8'))
                PRODUCT_NAMES[pid] = name
                sptr = lib.findStackByProductId(WAREHOUSE, pid)
                if sptr:
                    STACK_PTR_BY_ID[pid] = sptr
        # Now load per-stack items
        for pid in list(PRODUCT_NAMES.keys()):
            path = os.path.join(DATA_DIR, f"stack_{int(pid)}.txt")
            if not os.path.exists(path):
                continue
            # File is bottom->top; push in file order
            with open(path, 'r', encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    if line.startswith('ITEM:'):
                        # ITEM:batchId|productName|quantity|supplier|addedTime|unitPrice
                        _, rest = line.split(':', 1)
                        fields = rest.split('|')
                        if len(fields) < 6:
                            continue
                        batchId, productName, quantity, supplier, addedTime, unitPrice = fields[:6]
                        item = lib.createItem(batchId.encode('utf-8'), productName.encode('utf-8'), supplier.encode('utf-8'), float(unitPrice))
                        # overwrite addedTime to match file
                        try:
                            # assign bytes; ctypes char[] accepts bytes value
                            bytes_time = addedTime.encode('utf-8')
                            item.addedTime[:len(bytes_time)] = bytes_time  # type: ignore
                        except Exception:
                            pass
                        _set_current_stack(int(pid))
                        lib.pushToCurrentStack(WAREHOUSE, item)
    except Exception:
        pass

def _get_chain_order():
    """Return list of productIds in head->tail order by walking the native linked list.
    Uses Warehouse.current pointer and compares addresses with STACK_PTR_BY_ID to map to productIds.
    """
    order = []
    visited_ptrs = set()
    # Save and restore current pointer
    wc_ptr = ctypes.cast(WAREHOUSE, ctypes.POINTER(WarehouseC))
    orig = wc_ptr.contents.current
    try:
        # Navigate to head
        lib.navigateToHead(WAREHOUSE)
        while True:
            cur_ptr = wc_ptr.contents.current
            if not cur_ptr or cur_ptr in visited_ptrs:
                break
            visited_ptrs.add(cur_ptr)
            # Find matching productId by pointer address
            pid_match = None
            for pid, sptr in STACK_PTR_BY_ID.items():
                if sptr == cur_ptr:
                    pid_match = int(pid)
                    break
            if pid_match is not None:
                order.append(pid_match)
            else:
                # If we cannot resolve, break to avoid wrong ordering
                break
            # Move to next
            lib.navigateToNext(WAREHOUSE)
        return order
    finally:
        wc_ptr.contents.current = orig

@app.route('/api/queue/enqueue', methods=['POST'])
def api_enqueue():
    data = request.json
    if not data:
        return jsonify({'error': 'missing body'}), 400
    order = lib.createOrder(
        int(data['orderId']),
        data['customerName'].encode('utf-8'),
        data['productName'].encode('utf-8'),
        int(data['quantity']),
        float(data['totalAmount']),
        int(data.get('priority', 2))
    )
    ok = lib.enqueue(QUEUE, order)
    _persist_queue()
    return jsonify({'ok': bool(ok)})

@app.route('/api/queue/dequeue', methods=['POST'])
def api_dequeue():
    empty = lib.isEmpty(QUEUE)
    if empty:
        return jsonify({'error': 'empty'}), 204
    o = lib.dequeue(QUEUE)
    _persist_queue()
    # Attempt to decrement inventory stack for this product
    try:
        pid = _find_product_id_by_name(o.productName.decode('utf-8', 'ignore'))
        qty = int(o.quantity) if int(o.quantity) > 0 else 1
        popped = 0
        if pid is not None and _set_current_stack(int(pid)):
            for _ in range(qty):
                it = lib.popFromCurrentStack(WAREHOUSE)
                b0 = bytes(it.batchId)[:1]
                p0 = bytes(it.productName)[:1]
                if (not b0 or b0 == b"\x00") and (not p0 or p0 == b"\x00"):
                    break
                popped += 1
            if popped:
                _save_warehouse_to_files()
    except Exception:
        # non-fatal for order processing
        pass
    return jsonify({
        'orderId': o.orderId,
        'customerName': o.customerName.decode('utf-8', 'ignore'),
        'productName': o.productName.decode('utf-8', 'ignore'),
        'quantity': o.quantity,
        'totalAmount': o.totalAmount,
        'status': o.status.decode('utf-8', 'ignore'),
        'orderTime': o.orderTime.decode('utf-8', 'ignore'),
        'priority': o.priority,
        'inventoryDecremented': True if 'popped' in locals() and popped > 0 else False,
        'decrementCount': popped if 'popped' in locals() else 0,
    })

@app.route('/api/queue/empty', methods=['GET'])
def api_queue_empty():
    return jsonify({'empty': bool(lib.isEmpty(QUEUE))})

@app.route('/api/warehouse/addstack', methods=['POST'])
def api_addstack():
    data = request.json
    pid = int(data['productId'])
    pname = data['productName']
    ok = lib.addProductStack(WAREHOUSE, pid, pname.encode('utf-8'))
    # Update indices if added
    if ok:
        PRODUCT_NAMES[pid] = pname
        # Resolve and remember pointer for this productId
        sptr = lib.findStackByProductId(WAREHOUSE, pid)
        if sptr:
            STACK_PTR_BY_ID[pid] = sptr
    _save_warehouse_to_files()
    return jsonify({'ok': bool(ok)})

def _set_current_stack(product_id: int) -> bool:
    """Set the warehouse->current pointer to the stack for product_id using ctypes struct write."""
    sptr = STACK_PTR_BY_ID.get(product_id)
    if not sptr:
        # Try to resolve now if not cached
        sptr = lib.findStackByProductId(WAREHOUSE, int(product_id))
        if not sptr:
            return False
        STACK_PTR_BY_ID[product_id] = sptr
    wh = ctypes.cast(WAREHOUSE, ctypes.POINTER(WarehouseC)).contents
    # Create a new WarehouseC instance with updated current; assign back via memory write
    # Note: ctypes structures are mutable; reassigning field writes through the pointer.
    ctypes.cast(WAREHOUSE, ctypes.POINTER(WarehouseC)).contents.current = sptr
    return True

@app.route('/api/warehouse/reset', methods=['POST', 'GET'])
def api_warehouse_reset():
    """Hard reset the in-memory warehouse and delete warehouse files.
    Use this if you manually cleared files but still see stacks in the snapshot.
    """
    global WAREHOUSE
    try:
        # Free existing native structure
        if WAREHOUSE:
            try:
                lib.freeWarehouseLib(WAREHOUSE)
            except Exception:
                pass
        # Recreate fresh warehouse
        WAREHOUSE = lib.createWarehouse()
        # Clear Python-side indices
        PRODUCT_NAMES.clear()
        STACK_PTR_BY_ID.clear()
        # Delete files
        _delete_warehouse_files()
        return jsonify({'ok': True})
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500

@app.route('/api/warehouse/select', methods=['POST'])
def api_select_stack():
    data = request.json or {}
    pid = int(data.get('productId', -1))
    if pid < 0:
        return jsonify({'ok': False, 'error': 'missing productId'}), 400
    ok = _set_current_stack(pid)
    return jsonify({'ok': bool(ok)})

@app.route('/api/warehouse/push', methods=['POST'])
def api_push():
    data = request.json
    # Optional: target a specific stack by productId
    pid = data.get('productId')
    if pid is not None:
        if not _set_current_stack(int(pid)):
            # Auto-create stack if not found using provided productName
            pname = data.get('productName') or (data.get('item') or {}).get('productName')
            if not pname:
                return jsonify({'ok': False, 'error': 'stack-not-found'}), 404
            ok_add = lib.addProductStack(WAREHOUSE, int(pid), pname.encode('utf-8'))
            if ok_add:
                PRODUCT_NAMES[int(pid)] = pname
                sptr = lib.findStackByProductId(WAREHOUSE, int(pid))
                if sptr:
                    STACK_PTR_BY_ID[int(pid)] = sptr
                _set_current_stack(int(pid))
            else:
                return jsonify({'ok': False, 'error': 'stack-create-failed'}), 500
    item = lib.createItem(
        data['batchId'].encode('utf-8'),
        data['productName'].encode('utf-8'),
        data['supplier'].encode('utf-8'),
        float(data['unitPrice']),
    )
    ok = lib.pushToCurrentStack(WAREHOUSE, item)
    _save_warehouse_to_files()
    return jsonify({'ok': bool(ok)})

@app.route('/api/warehouse/pop', methods=['POST'])
def api_pop():
    data = request.json or {}
    pid = data.get('productId')
    if pid is not None:
        if not _set_current_stack(int(pid)):
            return jsonify({'ok': False, 'error': 'stack-not-found'}), 404
    it = lib.popFromCurrentStack(WAREHOUSE)
    # Safe empty-check without indexing into ctypes arrays
    b0 = bytes(it.batchId)[:1]
    p0 = bytes(it.productName)[:1]
    if (not b0 or b0 == b"\x00") and (not p0 or p0 == b"\x00"):
        return jsonify({'error': 'empty'}), 204
    _save_warehouse_to_files()
    return jsonify({
        'batchId': it.batchId.decode('utf-8', 'ignore'),
        'productName': it.productName.decode('utf-8', 'ignore'),
        'supplier': it.supplier.decode('utf-8', 'ignore'),
        'unitPrice': it.unitPrice,
        'addedTime': it.addedTime.decode('utf-8', 'ignore'),
    })

@app.route('/api/warehouse/test', methods=['GET'])
def api_warehouse_test():
    """Test endpoint to verify server is working."""
    return {"message": "test successful", "version": "3.0"}

@app.route('/api/warehouse/snapshot', methods=['GET'])
def api_warehouse_snapshot():
    """Return warehouse snapshot - main endpoint using working implementation."""
    print("[DEBUG] Snapshot function called - v5.0")
    print(f"[DEBUG] PRODUCT_NAMES: {PRODUCT_NAMES}")
    try:
        result_stacks = []
        
        # Collect all product stacks
        for product_id, product_name in PRODUCT_NAMES.items():
            try:
                if _set_current_stack(product_id):
                    # Read items from the persisted stack file instead of C memory
                    # This is more reliable than trying to traverse the C stack non-destructively
                    items = []
                    
                    # Read the stack file directly
                    stack_file = os.path.join(DATA_DIR, f"stack_{product_id}.txt")
                    if os.path.exists(stack_file):
                        try:
                            with open(stack_file, 'r', encoding='utf-8') as f:
                                for line in f:
                                    line = line.strip()
                                    if line.startswith("ITEM:"):
                                        # Parse: ITEM:INIT-3-939938-01|JBL Charge 5 Bluetooth Speaker|1|Initial Stock|10/24 17:58|179.99
                                        parts = line[5:].split('|')  # Remove "ITEM:" prefix
                                        if len(parts) >= 6:
                                            items.append({
                                                'productId': parts[0],
                                                'productName': parts[1],
                                                'quantity': int(parts[2]) if parts[2].isdigit() else 1,
                                                'supplier': parts[3],
                                                'unitPrice': float(parts[5]) if parts[5].replace('.', '').isdigit() else 0.0,
                                                'addedTime': parts[4]
                                            })
                        except Exception as file_error:
                            print(f"[DEBUG] Error reading stack file {stack_file}: {file_error}")
                    
                    print(f"[DEBUG] Stack {product_id} loaded {len(items)} items from file")
                    
                    # Build stack info
                    result_stacks.append({
                        'stackId': product_id,
                        'productName': product_name,
                        'itemCount': len(items),
                        'items': items
                    })
            except Exception as stack_error:
                print(f"[DEBUG] Error processing stack {product_id}: {stack_error}")
                continue
        
        # Manual JSON construction to avoid Flask key sorting
        result_json = '{"totalStacks":' + str(len(result_stacks)) + ',"stacks":['
        stack_parts = []
        for stack in result_stacks:
            stack_json = ('{"stackId":' + str(stack['stackId']) + 
                         ',"productName":"' + stack['productName'] + '"' +
                         ',"itemCount":' + str(stack['itemCount']) + 
                         ',"items":[')
            
            item_parts = []
            for item in stack['items']:
                item_json = ('{"productId":"' + item['productId'] + '"' +
                            ',"productName":"' + item['productName'] + '"' +
                            ',"quantity":' + str(item['quantity']) +
                            ',"supplier":"' + item['supplier'] + '"' +
                            ',"unitPrice":' + str(item['unitPrice']) +
                            ',"addedTime":"' + item['addedTime'] + '"}')
                item_parts.append(item_json)
            
            stack_json += ','.join(item_parts) + ']}'
            stack_parts.append(stack_json)
        
        result_json += ','.join(stack_parts) + '],"message":"Working endpoint - v5.0"}'
        
        print(f"[DEBUG] Final result: {result_json[:100]}...")
        return Response(result_json, mimetype='application/json')
        
    except Exception as e:
        print(f"[DEBUG] Snapshot error: {e}")
        return Response('{"totalStacks":0,"stacks":[],"error":"' + str(e) + '"}', 
                       mimetype='application/json')

@app.route('/api/warehouse/snapshot_new', methods=['GET'])  
def api_warehouse_snapshot_new():
    """Return warehouse snapshot - working version with actual data."""
    print("[DEBUG] Snapshot function called - v5.0")
    print(f"[DEBUG] PRODUCT_NAMES: {PRODUCT_NAMES}")
    try:
        result_stacks = []
        
        # Collect all product stacks
        for product_id, product_name in PRODUCT_NAMES.items():
            try:
                print(f"[DEBUG] Processing product {product_id}: {product_name}")
                # Select this stack
                if not _set_current_stack(int(product_id)):
                    print(f"[DEBUG] Could not select stack {product_id}")
                    continue
                    
                # Pop all items to examine, then restore
                items = []
                temp_items = []
                
                while True:
                    item = lib.popFromCurrentStack(WAREHOUSE)
                    # Check for empty stack (null/empty values)
                    if not item.batchId[:1] and not item.productName[:1]:
                        break
                        
                    item_data = {
                        'batchId': item.batchId.decode('utf-8', 'ignore'),
                        'productName': item.productName.decode('utf-8', 'ignore'),
                        'supplier': item.supplier.decode('utf-8', 'ignore'),
                        'unitPrice': float(item.unitPrice),
                        'addedTime': item.addedTime.decode('utf-8', 'ignore'),
                    }
                    items.append(item_data)
                    temp_items.append(item)
                
                # Restore items in reverse order (LIFO)
                for item in reversed(temp_items):
                    lib.pushToCurrentStack(WAREHOUSE, item)
                
                stack_data = {
                    'productId': int(product_id),
                    'productName': str(product_name),
                    'itemCount': len(items),
                    'items': list(reversed(items))  # Show newest first
                }
                result_stacks.append(stack_data)
                print(f"[DEBUG] Added stack {product_id} with {len(items)} items")
                
            except Exception as e:
                print(f"[DEBUG] Error processing stack {product_id}: {e}")
                continue
        
        response_data = {
            'totalStacks': len(result_stacks),
            'stacks': result_stacks,
            'message': f'Loaded {len(result_stacks)} stacks - v5.0'
        }
        
        # Use manual JSON response to avoid any Flask JSON issues
        import json
        from flask import Response
        json_str = json.dumps(response_data, separators=(',', ':'))
        return Response(json_str, mimetype='application/json')
        
    except Exception as e:
        print(f"[DEBUG] Critical error: {e}")
        import traceback
        traceback.print_exc()
        import json
        from flask import Response
        error_data = {'error': 'snapshot-failed', 'details': str(e)}
        json_str = json.dumps(error_data, separators=(',', ':'))
        return Response(json_str, status=500, mimetype='application/json')

@app.route('/api/queue/list', methods=['GET'])
def api_queue_list():
    # Drain queue to list, then restore in same order
    items = []
    tmp = []
    while not lib.isEmpty(QUEUE):
        o = lib.dequeue(QUEUE)
        od = {
            'orderId': o.orderId,
            'customerName': o.customerName.decode('utf-8', 'ignore'),
            'productName': o.productName.decode('utf-8', 'ignore'),
            'quantity': o.quantity,
            'totalAmount': o.totalAmount,
            'status': o.status.decode('utf-8', 'ignore'),
            'orderTime': o.orderTime.decode('utf-8', 'ignore'),
            'priority': o.priority,
        }
        items.append(od)
        tmp.append(o)
    # Restore by enqueueing in original order
    for o in tmp:
        lib.enqueue(QUEUE, o)
    return jsonify(items)

@app.route('/api/queue/reset', methods=['POST', 'GET'])
def api_queue_reset():
    """Clear the entire order queue and remove the persistence file."""
    try:
        # Drain native queue
        while not lib.isEmpty(QUEUE):
            _ = lib.dequeue(QUEUE)
        # Remove file if exists
        try:
            if os.path.exists(QUEUE_FILE):
                os.remove(QUEUE_FILE)
        except Exception:
            pass
        return jsonify({'ok': True})
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500

@app.route('/api/warehouse/status', methods=['GET'])
def api_warehouse_status():
    """Simple warehouse status endpoint to verify data loading."""
    return Response(
        f'{{"totalProducts":{len(PRODUCT_NAMES)},"products":{str(dict(PRODUCT_NAMES))},"message":"Direct check v1.0"}}',
        mimetype='application/json'
    )

@app.route('/api/warehouse/data', methods=['GET'])
def api_warehouse_data():
    """Working warehouse snapshot endpoint with file-based item loading."""
    result_stacks = []
    
    for product_id, product_name in PRODUCT_NAMES.items():
        items = []
        stack_file = os.path.join(DATA_DIR, f"stack_{product_id}.txt")
        
        if os.path.exists(stack_file):
            with open(stack_file, 'r', encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if line.startswith("ITEM:"):
                        parts = line[5:].split('|')
                        if len(parts) >= 6:
                            items.append({
                                'productId': parts[0],
                                'productName': parts[1],
                                'quantity': int(parts[2]) if parts[2].isdigit() else 1,
                                'supplier': parts[3],
                                'unitPrice': float(parts[5]) if parts[5].replace('.', '').replace('-', '').isdigit() else 0.0,
                                'addedTime': parts[4]
                            })
        
        result_stacks.append({
            'stackId': product_id,
            'productName': product_name,
            'itemCount': len(items),
            'items': items
        })
    
    # Manual JSON to avoid sorting issues
    result_json = '{"totalStacks":' + str(len(result_stacks)) + ',"stacks":['
    stack_parts = []
    for stack in result_stacks:
        stack_json = '{"stackId":' + str(stack['stackId']) + ',"productName":"' + stack['productName'] + '","itemCount":' + str(stack['itemCount']) + ',"items":['
        item_parts = []
        for item in stack['items']:
            item_json = '{"productId":"' + item['productId'] + '","productName":"' + item['productName'] + '","quantity":' + str(item['quantity']) + ',"supplier":"' + item['supplier'] + '","unitPrice":' + str(item['unitPrice']) + ',"addedTime":"' + item['addedTime'] + '"}'
            item_parts.append(item_json)
        stack_json += ','.join(item_parts) + ']}'
        stack_parts.append(stack_json)
    result_json += ','.join(stack_parts) + ']}'
    
    return Response(result_json, mimetype='application/json')

if __name__ == '__main__':
    print('Using DLL at:', DLL_PATH)
    # Load persisted state if present
    try:
        if os.path.exists(QUEUE_FILE):
            lib.loadQueueFromFile(QUEUE, QUEUE_FILE.encode('utf-8'))
    except Exception:
        pass
    _load_warehouse_from_files()
    app.run(port=5000, debug=True)
