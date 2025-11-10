#ifndef WAREHOUSE_API_H
#define WAREHOUSE_API_H

#ifdef _WIN32
#define EXPORT __declspec(dllexport)
#define CALLCONV __cdecl
#else
#define EXPORT
#define CALLCONV
#endif

#include <stddef.h>

#define MAX_STACK_SIZE 200
#define MAX_STRING 256

typedef struct {
    char batchId[50];
    char productName[MAX_STRING];
    char supplier[MAX_STRING];
    char addedTime[100];
    double unitPrice;
} InventoryItem;

typedef struct StackNode {
    int productId;
    char productName[MAX_STRING];
    InventoryItem stack[MAX_STACK_SIZE];
    int top;
    int maxCapacity;
    char memoryAddress[20];
    struct StackNode* next;
    struct StackNode* prev;
} StackNode;

typedef struct {
    StackNode* head;
    StackNode* tail;
    StackNode* current;
    int totalProducts;
} Warehouse;

/* Exported API (DLL) */
EXPORT Warehouse* CALLCONV warehouse_create(void);
EXPORT void CALLCONV warehouse_free(Warehouse* w);

EXPORT int CALLCONV warehouse_addProductStack(Warehouse* w, int productId, const char* productName);
EXPORT int CALLCONV warehouse_pushToCurrentStack(Warehouse* w, const InventoryItem* item);
EXPORT int CALLCONV warehouse_popFromCurrentStack(Warehouse* w, InventoryItem* outItem);
EXPORT int CALLCONV warehouse_peekCurrentStack(Warehouse* w, InventoryItem* outItem);

EXPORT int CALLCONV warehouse_navigateNext(Warehouse* w);
EXPORT int CALLCONV warehouse_navigatePrev(Warehouse* w);
EXPORT int CALLCONV warehouse_navigateHead(Warehouse* w);
EXPORT int CALLCONV warehouse_navigateTail(Warehouse* w);

EXPORT int CALLCONV warehouse_getTotalProducts(Warehouse* w);
EXPORT int CALLCONV warehouse_getCurrentStackSize(Warehouse* w);

EXPORT int CALLCONV warehouse_saveToFile(Warehouse* w, const char* filename);
EXPORT int CALLCONV warehouse_loadFromFile(Warehouse* w, const char* filename);

/* Helper to copy current product name into buffer. Returns required length or -1 on error. */
EXPORT int CALLCONV warehouse_getCurrentProductName(Warehouse* w, char* buf, int bufsize);

#endif // WAREHOUSE_API_H
