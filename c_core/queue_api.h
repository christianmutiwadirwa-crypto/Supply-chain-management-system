#ifndef QUEUE_API_H
#define QUEUE_API_H

#ifdef _WIN32
#define EXPORT __declspec(dllexport)
#define CALLCONV __cdecl
#else
#define EXPORT
#define CALLCONV
#endif

#include <stddef.h>

#define MAX_ORDERS 1000
#define MAX_STRING 256

typedef struct {
    int orderId;
    char customerName[MAX_STRING];
    char productName[MAX_STRING];
    int quantity;
    double totalAmount;
    char status[50];
    char orderTime[100];
    int priority;
} Order;

typedef struct OrderQueue OrderQueue;

/* Factory / lifetime */
EXPORT OrderQueue* CALLCONV queue_create(void);
EXPORT void CALLCONV queue_free(OrderQueue* q);

/* Operations */
EXPORT int CALLCONV queue_enqueue(OrderQueue* q, const Order* ord);
EXPORT int CALLCONV queue_dequeue(OrderQueue* q, Order* outOrder);
EXPORT int CALLCONV queue_peek(OrderQueue* q, Order* outOrder);
EXPORT int CALLCONV queue_getCount(OrderQueue* q);

/* Persistence */
EXPORT int CALLCONV queue_saveToFile(OrderQueue* q, const char* filename);
EXPORT int CALLCONV queue_loadFromFile(OrderQueue* q, const char* filename);

#endif // QUEUE_API_H
