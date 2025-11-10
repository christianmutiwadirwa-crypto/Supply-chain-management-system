#include "queue_api.h"
#include <stdlib.h>
#include <string.h>

/* Internal functions from queue.c */
void initQueue(struct OrderQueue* queue);
int isEmpty(struct OrderQueue* queue);
int isFull(struct OrderQueue* queue);
int enqueue(struct OrderQueue* queue, struct Order order);
struct Order dequeue(struct OrderQueue* queue);
struct Order peek(struct OrderQueue* queue);
void saveQueueToFile(struct OrderQueue* queue, const char* filename);
void loadQueueFromFile(struct OrderQueue* queue, const char* filename);

/* Define OrderQueue as in queue.c */
typedef struct {
    Order orders[MAX_ORDERS];
    int front;
    int rear;
    int count;
} OrderQueue;

EXPORT OrderQueue* CALLCONV queue_create(void) {
    OrderQueue* q = (OrderQueue*)malloc(sizeof(OrderQueue));
    if (!q) return NULL;
    initQueue(q);
    return q;
}

EXPORT void CALLCONV queue_free(OrderQueue* q) {
    if (!q) return;
    free(q);
}

EXPORT int CALLCONV queue_enqueue(OrderQueue* q, const Order* ord) {
    if (!q || !ord) return 0;
    return enqueue(q, *ord);
}

EXPORT int CALLCONV queue_dequeue(OrderQueue* q, Order* outOrder) {
    if (!q || !outOrder) return 0;
    Order o = dequeue(q);
    if (o.orderId == 0 && o.quantity == 0 && o.totalAmount == 0.0 && o.customerName[0] == '\0') return 0;
    *outOrder = o;
    return 1;
}

EXPORT int CALLCONV queue_peek(OrderQueue* q, Order* outOrder) {
    if (!q || !outOrder) return 0;
    Order o = peek(q);
    if (o.orderId == 0 && o.quantity == 0 && o.totalAmount == 0.0 && o.customerName[0] == '\0') return 0;
    *outOrder = o;
    return 1;
}

EXPORT int CALLCONV queue_getCount(OrderQueue* q) {
    if (!q) return 0;
    return q->count;
}

EXPORT int CALLCONV queue_saveToFile(OrderQueue* q, const char* filename) {
    if (!q || !filename) return 0;
    saveQueueToFile(q, filename);
    return 1;
}

EXPORT int CALLCONV queue_loadFromFile(OrderQueue* q, const char* filename) {
    if (!q || !filename) return 0;
    loadQueueFromFile(q, filename);
    return 1;
}
