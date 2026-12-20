#include "ncx_image_cache.hpp"
#include <cassert>
#include <iostream>
int main() {
    using Row = std::vector<uint16_t>;
    std::vector<float> a(12, .25f), b(a);
    b[3] = .75f;
    const std::vector<int> ids{9, 10, 11, 10, 13, 9, 10, 11, 10, 13};
    int calls = 0, hits = 0;
    auto encode = [&](Row &rows, int &gh, int &gw, std::string &) {
        gh = 1;
        gw = 2;
        rows.assign(4, ++calls);
        return true;
    };
    auto append = [&](NcxImageCache &cache, auto &pixels, int h, int w, int expect, bool hit) {
        auto key = ids;
        Row out;
        size_t cur = 0;
        std::string err;
        int before = hits, prev = calls;
        assert(cache.append(pixels, h, w, 2, ids, key, cur, out, encode, err, hits));
        assert(hits == before + hit && calls == prev + !hit);
        assert(cur == 4 && key[1] == key[3] && key[1] < 0 && key[2] == 11 && key[6] == 10);
        assert(out == Row(4, expect));
        return key[1];
    };
    NcxImageCache cache(16);
    int A = append(cache, a, 2, 2, 1, false);
    assert(append(cache, b, 2, 2, 2, false) != A);
    assert(append(cache, a, 2, 2, 1, true) == A);
    assert(append(cache, a, 1, 4, 3, false) != A);
    assert(append(cache, a, 2, 2, 1, true) == A);
    assert(append(cache, b, 2, 2, 4, false) != A);
    assert(cache.resident_bytes() == 16);
    auto pair = [&](bool swap) {
        auto key = ids;
        Row out;
        size_t cur = 0;
        std::string err;
        for (int i = 0; i < 2; ++i) {
            assert(cache.append((i != swap) ? b : a, 2, 2, 2, ids, key, cur, out, encode, err, hits));
        }
        assert(out.size() == 8 && out.front() == (swap ? 4 : 1) && out.back() == (swap ? 1 : 4));
        assert(key[1] != key[6] && key[1] == key[3] && key[6] == key[8]);
        assert(!cache.append(a, 2, 2, 2, ids, key, cur, out, encode, err, hits));
        assert(err == "not_enough_image_markers");
        return key;
    };
    assert(pair(false) != pair(true));
    NcxImageCache off(0);
    int first = append(off, a, 2, 2, 5, false);
    assert(append(off, a, 2, 2, 6, false) != first && off.resident_bytes() == 0);
    size_t cur = 0;
    Row out;
    std::string err;
    auto key = ids;
    assert(!cache.append(a, 3, 2, 2, ids, key, cur, out, encode, err, hits));
    auto fail = [](Row &, int &, int &, std::string &) { return false; };
    assert(!cache.append(a, 1, 4, 2, ids, key, cur, out, fail, err, hits));
    assert(cur == 0 && out.empty() && key == ids);
    assert(append(cache, a, 1, 4, 7, false) != A);
    std::cout << "Vision cache tests passed\n";
}
