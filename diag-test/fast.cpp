// Compile with generated weights from fast.py. The only run-time feature input
// is a Python list of the six-field tuples supplied to the reference selector.
#include <Python.h>
#include <algorithm>
#include <cmath>
#include <iterator>
#include <tuple>
#include <utility>
#include "weights.h"

using Score = std::pair<double,int>;

struct Best {
    Score slots[4];
    int count = 0;
    void add(Score value) {
        int j = count;
        if (count < 3) ++count;
        while (j && slots[j-1] < value) {
            slots[j] = slots[j-1];
            --j;
        }
        slots[j] = value;
    }
    void allow_empty(int id) { slots[count++] = {0., id}; }
};

extern "C" int choose(PyObject *pool, int rate, int cap, int learned, int plan) {
    const int setting = cap == 1000;
    const double dt = 1. / rate;
    auto &errors = residuals[setting];
    auto alive = [&](double x) {
        return std::end(errors) - std::upper_bound(std::begin(errors), std::end(errors), x);
    };
    int oldest = -1;
    Best now, next, later;
    for (Py_ssize_t j=0; j<PyList_Size(pool); ++j) {
        PyObject *p = PyList_GetItem(pool,j);
        const int id = PyLong_AsLong(PyTuple_GetItem(p,0));
        if (oldest < 0 || oldest > id) oldest = id;
        const double age = PyFloat_AsDouble(PyTuple_GetItem(p,1));
        if (age < .21) continue;
        const double ack = PyLong_AsLong(PyTuple_GetItem(p,2));
        const double lead = PyFloat_AsDouble(PyTuple_GetItem(p,3));
        const double x[] = {age, ack, lead, lead-age, PyFloat_AsDouble(PyTuple_GetItem(p,4)),
                            PyFloat_AsDouble(PyTuple_GetItem(p,5)), double(cap)};
        double value;
        if (learned) {
            value = probability(x);
        } else {
            const double delta = lead-tuning[setting][0]-tuning[setting][1]*(age-.5);
            value = (ack == 1 ? 1. : .01) / (1. + 4.*delta*delta);
        }
        now.add({value,id});
        if (!plan || age+dt >= 1.) continue;
        const double offset = age-lead+.010;
        const double base = alive(offset);
        if (!base) continue;
        for (int k=1; k<=2 && age+k*dt < 1.; ++k) {
            const auto remaining = alive(offset+k*dt);
            if (!remaining) break;
            (k==1 ? next : later).add({value*(remaining/base),id});
        }
    }
    if (!now.count) return oldest;
    if (!plan) return now.slots[0].second;
    next.allow_empty(-2);
    later.allow_empty(-3);
    std::tuple<double,double,int> best{-1.,-1.,-1};
    for (int i=0; i<now.count; ++i) {
        auto [v,a] = now.slots[i];
        for (int j=0; j<next.count; ++j) {
            auto [w,b] = next.slots[j];
            if (a==b) continue;
            for (int k=0; k<later.count; ++k) {
                auto [u,c] = later.slots[k];
                if (a!=c && b!=c) best = std::max(best,std::make_tuple(v+w+u,v,a));
            }
        }
    }
    return std::get<2>(best);
}
