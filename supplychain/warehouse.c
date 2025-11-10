#include "pch.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#define MAX_STACK_SIZE 200
#define MAX_STRING 256

#ifdef _WIN32
#define DLL_EXPORT __declspec(dllexport)
#define STRCPY_SAFE(dest, src) strcpy_s(dest, sizeof(dest), src)
#else
#define DLL_EXPORT
#define STRCPY_SAFE(dest, src) strncpy(dest, src, sizeof(dest) - 1)
#endif

#ifdef __cplusplus
extern "C" {
#endif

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
        struct StackNode* next;
        struct StackNode* prev;
    } StackNode;

    typedef struct {
        StackNode* head;
        StackNode* tail;
        StackNode* current;
        int totalProducts;
    } Warehouse;

    // ----------------------- Core Functions ----------------------- //

    DLL_EXPORT Warehouse* createWarehouse() {
        Warehouse* warehouse = (Warehouse*)malloc(sizeof(Warehouse));
        if (!warehouse) return NULL;
        warehouse->head = warehouse->tail = warehouse->current = NULL;
        warehouse->totalProducts = 0;
        srand((unsigned int)time(NULL));
        return warehouse;
    }

    DLL_EXPORT void freeWarehouseLib(Warehouse* warehouse) {
        if (!warehouse) return;
        StackNode* node = warehouse->head;
        while (node) {
            StackNode* next = node->next;
            free(node);
            node = next;
        }
        free(warehouse);
    }

    DLL_EXPORT StackNode* createStackNode(int productId, const char* productName) {
        StackNode* newNode = (StackNode*)malloc(sizeof(StackNode));
        if (!newNode) return NULL;
        newNode->productId = productId;
        STRCPY_SAFE(newNode->productName, productName);
        newNode->top = -1;
        newNode->maxCapacity = MAX_STACK_SIZE;
        newNode->next = newNode->prev = NULL;
        return newNode;
    }

    DLL_EXPORT int addProductStack(Warehouse* warehouse, int productId, const char* productName) {
        if (!warehouse) return 0;
        StackNode* newStack = createStackNode(productId, productName);
        if (!newStack) return 0;

        if (!warehouse->head) {
            warehouse->head = warehouse->tail = warehouse->current = newStack;
        }
        else {
            warehouse->tail->next = newStack;
            newStack->prev = warehouse->tail;
            warehouse->tail = newStack;
        }

        warehouse->totalProducts++;
        return 1;
    }

    DLL_EXPORT StackNode* findStackByProductId(Warehouse* warehouse, int productId) {
        if (!warehouse) return NULL;
        StackNode* current = warehouse->head;
        while (current) {
            if (current->productId == productId) return current;
            current = current->next;
        }
        return NULL;
    }

    // Navigation
    DLL_EXPORT void navigateToNext(Warehouse* warehouse) {
        if (warehouse && warehouse->current && warehouse->current->next)
            warehouse->current = warehouse->current->next;
    }

    DLL_EXPORT void navigateToPrev(Warehouse* warehouse) {
        if (warehouse && warehouse->current && warehouse->current->prev)
            warehouse->current = warehouse->current->prev;
    }

    DLL_EXPORT void navigateToHead(Warehouse* warehouse) {
        if (warehouse) warehouse->current = warehouse->head;
    }

    DLL_EXPORT void navigateToTail(Warehouse* warehouse) {
        if (warehouse) warehouse->current = warehouse->tail;
    }

    // Stack operations
    DLL_EXPORT int pushToCurrentStack(Warehouse* warehouse, InventoryItem item) {
        if (!warehouse || !warehouse->current) return 0;
        StackNode* stack = warehouse->current;
        if (stack->top >= stack->maxCapacity - 1) return 0;
        stack->top++;
        stack->stack[stack->top] = item;
        return 1;
    }

    DLL_EXPORT InventoryItem popFromCurrentStack(Warehouse* warehouse) {
        InventoryItem emptyItem = { 0 };
        if (!warehouse || !warehouse->current) return emptyItem;
        StackNode* stack = warehouse->current;
        if (stack->top < 0) return emptyItem;
        return stack->stack[stack->top--];
    }

    DLL_EXPORT InventoryItem peekCurrentStack(Warehouse* warehouse) {
        InventoryItem emptyItem = { 0 };
        if (!warehouse || !warehouse->current) return emptyItem;
        StackNode* stack = warehouse->current;
        if (stack->top < 0) return emptyItem;
        return stack->stack[stack->top];
    }

    DLL_EXPORT InventoryItem createItem(const char* batchId, const char* productName, const char* supplier, double price) {
        InventoryItem item = { 0 };
        STRCPY_SAFE(item.batchId, batchId);
        STRCPY_SAFE(item.productName, productName);
        STRCPY_SAFE(item.supplier, supplier);
        item.unitPrice = price;

        time_t t = time(NULL);
        struct tm* timeInfo = localtime(&t);
        strftime(item.addedTime, sizeof(item.addedTime), "%m/%d %H:%M", timeInfo);
        return item;
    }

#ifdef __cplusplus
}
#endif
