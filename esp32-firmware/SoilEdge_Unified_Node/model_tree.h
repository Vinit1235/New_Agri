// Auto-generated header for the ESP32 soil-AI model
// Trained on 10000 real samples (Smart-Agriculture.csv)
// Returns the 5-class spec action code:
//   0 = monitor, 1 = irrigate, 2 = amend, 3 = leach, 4 = reclamation
#ifndef MODEL_TREE_H
#define MODEL_TREE_H

#ifdef __cplusplus
extern "C" {
#endif

int classify(float ph, float temperature, float moisture, float ec);

#ifdef __cplusplus
}
#endif

#endif
