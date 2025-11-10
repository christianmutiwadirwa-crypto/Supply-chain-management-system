import ctypes
from ctypes import *

dll = ctypes.CDLL(r"C:\Users\Lenovo\OneDrive\Desktop\ds\supplychain\x64\Debug\supplychain.dll")

class Order(Structure):
    _fields_ = [
        ("orderId", c_int),
        ("customerName", c_char * 256),
        ("productName", c_char * 256),
        ("quantity", c_int),
        ("totalAmount", c_double),
        ("status", c_char * 50),
        ("orderTime", c_char * 100),
        ("priority", c_int),
    ]

dll.createQueue.restype = c_void_p
dll.enqueue.argtypes = [c_void_p, Order]
dll.enqueue.restype = c_int
dll.dequeue.argtypes = [c_void_p]
dll.dequeue.restype = Order
dll.isEmpty.argtypes = [c_void_p]
dll.isEmpty.restype = c_int

class InventoryItem(Structure):
    _fields_ = [
        ("batchId", c_char * 50),
        ("productName", c_char * 256),
        ("supplier", c_char * 256),
        ("addedTime", c_char * 100),
        ("unitPrice", c_double)
    ]

dll.createWarehouse.restype = c_void_p
dll.addProductStack.argtypes = [c_void_p, c_int, c_char_p]
dll.addProductStack.restype = c_int
dll.createItem.argtypes = [c_char_p, c_char_p, c_char_p, c_double]
dll.createItem.restype = InventoryItem
dll.pushToCurrentStack.argtypes = [c_void_p, InventoryItem]
dll.pushToCurrentStack.restype = c_int
dll.popFromCurrentStack.argtypes = [c_void_p]
dll.popFromCurrentStack.restype = InventoryItem

# ================== TEST QUEUE =====================
print("\n=== Testing Order Queue ===")
queue = dll.createQueue()

order = Order()
order.orderId = 1
order.customerName = b"ROONEY"
order.productName = b"Laptop"
order.quantity = 5
order.totalAmount = 5000.00
order.status = b"Pending"
order.priority = 1

dll.enqueue(queue, order)
empty = dll.isEmpty(queue)
print("Is queue empty after enqueue?:", empty == 1)

deq = dll.dequeue(queue)
print("Dequeued Order:", deq.orderId, deq.customerName.decode(), deq.productName.decode(), deq.quantity)

print("\n=== Testing Warehouse Stack ===")
warehouse = dll.createWarehouse()

dll.addProductStack(warehouse, 101, b"Mobile")

item = dll.createItem(b"B001", b"Mobile", b"Samsung", 299.99)
dll.pushToCurrentStack(warehouse, item)

popped = dll.popFromCurrentStack(warehouse)
print("Popped Item:", popped.batchId.decode(), popped.productName.decode(), popped.supplier.decode(), popped.unitPrice)
