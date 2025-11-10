#include "warehouse_api.h"
#include <stdlib.h>
#include <string.h>

/* Forward declarations of internal functions from warehouse.c */
void initWarehouse(Warehouse* warehouse);
void freeWarehouse(Warehouse* warehouse);
void addProductStack(Warehouse* warehouse, int productId, const char* productName);
StackNode* findStackByProductId(Warehouse* warehouse, int productId);
int pushToCurrentStack(Warehouse* warehouse, InventoryItem item);
InventoryItem popFromCurrentStack(Warehouse* warehouse);
InventoryItem peekCurrentStack(Warehouse* warehouse);
void navigateToNext(Warehouse* warehouse);
void navigateToPrev(Warehouse* warehouse);
void navigateToHead(Warehouse* warehouse);
void navigateToTail(Warehouse* warehouse);
void saveWarehouseToFile(Warehouse* warehouse, const char* filename);
void loadWarehouseFromFile(Warehouse* warehouse, const char* filename);

EXPORT Warehouse* CALLCONV warehouse_create(void) {
    Warehouse* w = (Warehouse*)malloc(sizeof(Warehouse));
    if (!w) return NULL;
    initWarehouse(w);
    return w;
}

EXPORT void CALLCONV warehouse_free(Warehouse* w) {
    if (!w) return;
    freeWarehouse(w);
    free(w);
}

EXPORT int CALLCONV warehouse_addProductStack(Warehouse* w, int productId, const char* productName) {
    if (!w || !productName) return 0;
    addProductStack(w, productId, productName);
    return 1;
}

EXPORT int CALLCONV warehouse_pushToCurrentStack(Warehouse* w, const InventoryItem* item) {
    if (!w || !item) return 0;
    return pushToCurrentStack(w, *item);
}

EXPORT int CALLCONV warehouse_popFromCurrentStack(Warehouse* w, InventoryItem* outItem) {
    if (!w || !outItem) return 0;
    InventoryItem it = popFromCurrentStack(w);
    /* detect empty item by checking batchId first char and price==0 */
    if (it.batchId[0] == '\0' && it.unitPrice == 0.0) return 0;
    *outItem = it;
    return 1;
}

EXPORT int CALLCONV warehouse_peekCurrentStack(Warehouse* w, InventoryItem* outItem) {
    if (!w || !outItem) return 0;
    InventoryItem it = peekCurrentStack(w);
    if (it.batchId[0] == '\0' && it.unitPrice == 0.0) return 0;
    *outItem = it;
    return 1;
}

EXPORT int CALLCONV warehouse_navigateNext(Warehouse* w) {
    if (!w) return 0;
    navigateToNext(w);
    return (w->current != NULL);
}

EXPORT int CALLCONV warehouse_navigatePrev(Warehouse* w) {
    if (!w) return 0;
    navigateToPrev(w);
    return (w->current != NULL);
}

EXPORT int CALLCONV warehouse_navigateHead(Warehouse* w) {
    if (!w) return 0;
    navigateToHead(w);
    return (w->current != NULL);
}

EXPORT int CALLCONV warehouse_navigateTail(Warehouse* w) {
    if (!w) return 0;
    navigateToTail(w);
    return (w->current != NULL);
}

EXPORT int CALLCONV warehouse_getTotalProducts(Warehouse* w) {
    if (!w) return 0;
    return w->totalProducts;
}

EXPORT int CALLCONV warehouse_getCurrentStackSize(Warehouse* w) {
    if (!w || !w->current) return 0;
    return (w->current->top + 1);
}

EXPORT int CALLCONV warehouse_saveToFile(Warehouse* w, const char* filename) {
    if (!w || !filename) return 0;
    saveWarehouseToFile(w, filename);
    return 1;
}

EXPORT int CALLCONV warehouse_loadFromFile(Warehouse* w, const char* filename) {
    if (!w || !filename) return 0;
    loadWarehouseFromFile(w, filename);
    return 1;
}

EXPORT int CALLCONV warehouse_getCurrentProductName(Warehouse* w, char* buf, int bufsize) {
    if (!w || !buf || !w->current) return -1;
    int needed = (int)strlen(w->current->productName) + 1;
    if (bufsize <= 0) return needed;
    strncpy(buf, w->current->productName, bufsize-1);
    buf[bufsize-1] = '\0';
    return needed;
}
