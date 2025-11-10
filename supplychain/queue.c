#include "pch.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#define MAX_ORDERS 1000
#define MAX_STRING 256

#ifdef _WIN32
#define DLL_EXPORT __declspec(dllexport)
#else
#define DLL_EXPORT
#endif

#ifdef __cplusplus
extern "C" {
#endif

    // Order structure
    typedef struct {
        int orderId;
        char customerName[MAX_STRING];
        char productName[MAX_STRING];
        int quantity;
        double totalAmount;
        char status[50];
        char orderTime[100];
        int priority; // 1=High, 2=Medium, 3=Low
    } Order;

    // Queue structure
    typedef struct {
        Order orders[MAX_ORDERS];
        int front;
        int rear;
        int count;
    } OrderQueue;

    // ----------------------- Core Functions ----------------------- //

    DLL_EXPORT OrderQueue* createQueue() {
        OrderQueue* queue = (OrderQueue*)malloc(sizeof(OrderQueue));
        if (!queue) return NULL;
        queue->front = 0;
        queue->rear = -1;
        queue->count = 0;
        return queue;
    }

    DLL_EXPORT void freeQueueLib(OrderQueue* queue) {
        if (!queue) return;
        free(queue);
    }

    DLL_EXPORT int isEmpty(OrderQueue* queue) {
        if (!queue) return 1;
        return (queue->count == 0);
    }

    DLL_EXPORT int isFull(OrderQueue* queue) {
        if (!queue) return 0;
        return (queue->count == MAX_ORDERS);
    }

    DLL_EXPORT int enqueue(OrderQueue* queue, Order order) {
        if (!queue || isFull(queue)) return 0;
        queue->rear = (queue->rear + 1) % MAX_ORDERS;
        queue->orders[queue->rear] = order;
        queue->count++;
        return 1;
    }

    DLL_EXPORT Order dequeue(OrderQueue* queue) {
        Order emptyOrder = { 0 };
        if (!queue || isEmpty(queue)) return emptyOrder;

        Order processedOrder = queue->orders[queue->front];
        queue->front = (queue->front + 1) % MAX_ORDERS;
        queue->count--;
        return processedOrder;
    }

    DLL_EXPORT Order peek(OrderQueue* queue) {
        Order emptyOrder = { 0 };
        if (!queue || isEmpty(queue)) return emptyOrder;
        return queue->orders[queue->front];
    }

    // Create a new order safely
    DLL_EXPORT Order createOrder(int id, const char* customer, const char* product, int qty, double amount, int priority) {
        Order newOrder = { 0 };
        newOrder.orderId = id;

        // Safe string copy
        strcpy_s(newOrder.customerName, sizeof(newOrder.customerName), customer);
        strcpy_s(newOrder.productName, sizeof(newOrder.productName), product);
        strcpy_s(newOrder.status, sizeof(newOrder.status), "Pending");

        newOrder.quantity = qty;
        newOrder.totalAmount = amount;
        newOrder.priority = priority;

        // Set current time
        time_t t = time(NULL);
        struct tm* timeInfo = localtime(&t);
        strftime(newOrder.orderTime, sizeof(newOrder.orderTime), "%Y-%m-%d %H:%M:%S", timeInfo);

        return newOrder;
    }

    // Save queue to file
    DLL_EXPORT void saveQueueToFile(OrderQueue* queue, const char* filename) {
        if (!queue || !filename) return;
        FILE* file = fopen(filename, "w");
        if (!file) return;

        fprintf(file, "QUEUE_COUNT:%d\n", queue->count);
        // Note: FRONT and REAR saved for debugging only; load always normalizes to front=0, rear=count-1
        fprintf(file, "FRONT:0\n");
        fprintf(file, "REAR:%d\n", queue->count > 0 ? queue->count - 1 : -1);

        int current = queue->front;
        for (int i = 0; i < queue->count; i++) {
            Order ord = queue->orders[current];
            fprintf(file, "ORDER:%d|%s|%s|%d|%.2f|%s|%s|%d\n",
                ord.orderId,
                ord.customerName,
                ord.productName,
                ord.quantity,
                ord.totalAmount,
                ord.status,
                ord.orderTime,
                ord.priority
            );
            current = (current + 1) % MAX_ORDERS;
        }

        fclose(file);
    }

    // Load queue from file
    DLL_EXPORT void loadQueueFromFile(OrderQueue* queue, const char* filename) {
        if (!queue || !filename) return;
        FILE* file = fopen(filename, "r");
        if (!file) return;

        char line[1024];
        queue->front = 0;
        queue->rear = -1;
        queue->count = 0;

        while (fgets(line, sizeof(line), file)) {
            if (strncmp(line, "ORDER:", 6) == 0) {
                Order ord = { 0 };

                sscanf_s(line, "ORDER:%d|%255[^|]|%255[^|]|%d|%lf|%49[^|]|%99[^|]|%d",
                    &ord.orderId,
                    ord.customerName, (unsigned)_countof(ord.customerName),
                    ord.productName, (unsigned)_countof(ord.productName),
                    &ord.quantity,
                    &ord.totalAmount,
                    ord.status, (unsigned)_countof(ord.status),
                    ord.orderTime, (unsigned)_countof(ord.orderTime),
                    &ord.priority
                );

                if (!isFull(queue)) {
                    queue->rear = (queue->rear + 1) % MAX_ORDERS;
                    queue->orders[queue->rear] = ord;
                    queue->count++;
                }
            }
        }

        fclose(file);
    }

#ifdef __cplusplus
}
#endif
