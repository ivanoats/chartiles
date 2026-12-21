// Native inspection for the pinned Shilshole case. Run in a fresh directory.
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "tile57.h"

static const char *cell_path = "ENC_ROOT/US5SEAGK/US5SEAGK.000";
static const char *archive = "bake/US5SEAGK/US5SEAGK.pmtiles";

static void check(int status, const char *operation) {
    if (status) {
        fprintf(stderr, "%s failed (%d)\n", operation, status);
        exit(EXIT_FAILURE);
    }
}

static void save(const char *path, uint8_t *data, size_t size) {
    FILE *file = fopen(path, "wb");
    if (!file) {
        perror(path);
        exit(EXIT_FAILURE);
    }
    size_t written = fwrite(data, 1, size, file);
    int error = fclose(file);
    tile57_free(data);
    check(written != size || error, path);
}

static void pick(void *ctx, const char *cls, size_t n, const char *attr, size_t m,
                 const char *cell, size_t k) {
    uint8_t *out = NULL;
    size_t len = 0;
    check(tile57_s57_report(cls, n, cell, k, attr, m, &out, &len, NULL), "s57_report");
    // Probe IDs, class codes and cell names in this case are alphanumeric.
    printf("{\"probe\":\"%s\",\"class\":\"%.*s\",\"cell\":\"%.*s\","
           "\"attributes\":%.*s,\"report\":%.*s}\n",
           (const char *)ctx, (int)n, cls, (int)k, cell, (int)m, attr, (int)len, (char *)out);
    tile57_free(out);
}

int main(void) {
    check(strcmp(tile57_version(), "0.4.0"), "expected libtile57 0.4.0");
    uint8_t *out = NULL;
    size_t len = 0;
    check(tile57_enc_charts(cell_path, &out, &len, NULL), "enc_charts");
    save("inventory.json", out, len);
    check(tile57_enc_features(cell_path, "BOYLAT,LIGHTS,WRECKS,DEPCNT", &out, &len, NULL),
          "enc_features");
    save("source.json", out, len);

    tile57_chart *chart = NULL;
    check(tile57_chart_open(archive, &chart, NULL), "chart_open");
    double lon, lat;
    char label[32];
    int fields;
    while ((fields = scanf("%31s %lf %lf", label, &lon, &lat)) == 3) {
        tile57_query_cb cb = {label, pick};
        check(tile57_chart_query(chart, lon, lat, 16, &cb, NULL), "chart_query");
    }
    tile57_chart_close(chart);
    check(fields != EOF || ferror(stdin) || fflush(stdout) || ferror(stdout), "probe I/O");
    return 0;
}
