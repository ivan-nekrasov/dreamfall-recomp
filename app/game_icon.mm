#include "game_icon.h"
#include "gpu/d3d9_common.h"

#import <CoreImage/CoreImage.h>
#import <ImageIO/ImageIO.h>

#include <algorithm>
#include <cmath>

namespace {
using Bytes = std::vector<uint8_t>;
constexpr int side = 1648, canvas = 2048, inset = (canvas - side) / 2;

// First DDS of the requested dimensions. Only its top mip is needed, in straight BGRA.
Bytes texture(NSData *pak, uint32_t w, uint32_t h) {
    const auto *data = static_cast<const uint8_t *>(pak.bytes);
    const size_t count = w * h, length = pak.length;
    for (size_t i = 0; i + 128 <= length; ++i) {
        const auto *p = data + i;
        if (p[0] != 'D' || memcmp(p, "DDS |\0\0\0", 8))
            continue;
        uint32_t header[32];
        memcpy(header, p, sizeof header);
        if (header[3] != h || header[4] != w)
            continue;
        const auto *format = header + 19; // DDS_PIXELFORMAT, starting at byte 76
        size_t available = length - i - 128;
        Bytes pixels;
        if (format[2] == d9gpu::FMT_DXT5 && available >= count)
            d9gpu::decode_dxt(p + 128, w, h, format[2], pixels);
        else if (format[2] == 0 && format[3] == 32 && format[4] == 0xff0000 &&
                 format[5] == 0xff00 && format[6] == 0xff && available >= 4 * count)
            pixels.assign(p + 128, p + 128 + 4 * count);
        return pixels;
    }
    return {};
}

uint8_t byte(double x) {
    return std::clamp(x, 0., 255.);
}

CIImage *bitmap(const Bytes &pixels, int w, int h, CIFormat format) {
    NSData *data = [NSData dataWithBytes:pixels.data() length:pixels.size()];
    return [CIImage imageWithBitmapData:data bytesPerRow:pixels.size() / h size:CGSizeMake(w, h)
                                format:format colorSpace:nil];
}

CIImage *scale(CIImage *image, double factor) {
    return [image imageByApplyingFilter:@"CILanczosScaleTransform"
                    withInputParameters:@{kCIInputScaleKey : @(factor), kCIInputAspectRatioKey : @1}];
}

Bytes render(CIContext *ctx, CIImage *image, int n, CIFormat format) {
    size_t row = n * (format == kCIFormatBGRA8 ? 4 : 1);
    Bytes pixels(row * n);
    [ctx render:image toBitmap:pixels.data() rowBytes:row bounds:CGRectMake(0, 0, n, n)
         format:format colorSpace:nil];
    return pixels;
}

// Split the pencil drawing into its broad shading and the fine strokes above it.
Bytes ground(CIContext *ctx, const Bytes &menu, bool small) {
    const int n = small ? 1024 : 775, left = 1024 - n / 2, top = small ? 0 : 109;
    Bytes tone(n * n);
    for (int y = 0; y < n; ++y)
        for (int x = 0; x < n; ++x) {
            auto p = &menu[4 * ((top + y) * 2048 + left + x)];
            tone[y * n + x] = std::round(.299 * p[2] + .587 * p[1] + .114 * p[0]);
        }
    CIImage *gray = [bitmap(tone, n, n, kCIFormatR8) imageByClampingToExtent];
    Bytes soft = render(ctx, [gray imageByApplyingGaussianBlurWithSigma:14], n, kCIFormatR8);
    for (int i = 0; i < n * n; ++i) {
        tone[i] = byte(80 + 4 * (tone[i] - soft[i]));
        soft[i] = byte(2 * soft[i]);
    }
    auto enlarge = [&](const Bytes &v) {
        return render(ctx, scale(bitmap(v, n, n, kCIFormatR8), double(side) / n), side, kCIFormatR8);
    };
    tone = enlarge(tone);
    soft = enlarge(soft);
    Bytes pixels(side * side * 4);
    for (int y = 0; y < side; ++y)
        for (int x = 0; x < side; ++x) {
            int i = y * side + x;
            double t = std::pow(std::min(1., std::hypot(x - side / 2, y - side / 2) / (.68 * side)), 1.25);
            double light = .72 + .75 * soft[i] / 255;
            double line = (tone[i] - 80) / 255.;
            double highlight = std::max(0., line) * (small ? .25 : 2.);
            double shade = std::min(0., line) * 60;
            pixels[4 * i] = byte((214 - 156 * t) * light + 255 * highlight + shade);
            pixels[4 * i + 1] = byte((92 - 78 * t) * light + 205 * highlight + shade);
            pixels[4 * i + 2] = byte((104 - 84 * t) * light + 215 * highlight + shade);
        }
    return pixels;
}

CIImage *foreground(Bytes &pixels, bool small) {
    CIImage *layer;
    if (small) {
        // The title's D with ten pixels of padding. Core Image measures y from the bottom.
        layer = [bitmap(pixels, 2048, 512, kCIFormatBGRA8) imageByCroppingToRect:CGRectMake(84, 204, 191, 208)];
    } else {
        for (size_t i = 0; i < pixels.size(); i += 4) {
            auto p = &pixels[i];
            p[3] = byte(std::max({p[0], p[1], p[2]}) * p[3] * 2.4 / 255);
            p[0] = 255;
            p[1] = 214;
            p[2] = 226;
        }
        layer = bitmap(pixels, 1024, 1024, kCIFormatBGRA8);
    }
    double height = std::round(side * (small ? .66 : .93));
    layer = scale([layer imageByPremultiplyingAlpha], height / layer.extent.size.height);
    // Leave the odd pixel at the right and bottom, as in the original paste.
    double x = std::floor(side / 2 - CGRectGetMidX(layer.extent));
    double y = std::ceil(side / 2 - CGRectGetMidY(layer.extent));
    return [layer imageByApplyingTransform:CGAffineTransformMakeTranslation(x, y)];
}

CIImage *icon(CIContext *ctx, const Bytes &menu, Bytes &overlay, bool small) {
    Bytes picture = ground(ctx, menu, small);
    CIImage *layer = foreground(overlay, small);
    Bytes ink = render(ctx, layer, side, kCIFormatBGRA8);
    Bytes glow = render(ctx, [layer imageByApplyingGaussianBlurWithSigma:small ? 90 : 30], side, kCIFormatBGRA8);

    // A rounded square with slightly fuller corners than circular arcs.
    constexpr double radius = side * .25;
    auto corner = [](int x) {
        return std::pow(std::max(0., 1 - (std::min(x, side - 1 - x) + .5) / radius), 2.5);
    };
    Bytes shadow(side * side);
    for (int y = 0; y < side; ++y)
        for (int x = 0; x < side; ++x) {
            int i = (y * side + x) * 4;
            double edge = (1 - std::pow(corner(x) + corner(y), .4)) * radius;
            double mask = std::clamp(edge + .5, 0., 1.);
            shadow[i / 4] = byte(mask * 255 * .45);
            picture[i + 3] = byte(mask * 255);
            // Screen the glow onto the background, then composite the premultiplied ink.
            for (int c = i; c < i + 3; ++c) {
                int light = byte(glow[c] * (small ? 1.2 : 1.5));
                int screen = 255 - (255 - picture[c]) * (255 - light) / 255;
                double color = ink[c] + screen * (1 - ink[i + 3] / 255.);
                picture[c] = byte(std::round(mask * color));
            }
        }
    CIImage *tile = [bitmap(picture, side, side, kCIFormatBGRA8)
        imageByApplyingTransform:CGAffineTransformMakeTranslation(inset, inset)];
    CIImage *shade = [bitmap(shadow, side, side, kCIFormatA8)
        imageByApplyingTransform:CGAffineTransformMakeTranslation(inset, inset - 20)];
    return [[tile imageByCompositingOverImage:[shade imageByApplyingGaussianBlurWithSigma:24]]
        imageByCroppingToRect:CGRectMake(0, 0, canvas, canvas)];
}
} // namespace

bool game_icon_write(const std::string &game_dir, const std::string &out_icns, std::string *error) {
    @autoreleasepool {
        auto fail = [&](const char *message) {
            if (error)
                *error = message;
            return false;
        };
        NSData *pak = [NSData dataWithContentsOfFile:@((game_dir + "/bin/res/startup.pak").c_str())
                                             options:NSDataReadingMappedIfSafe error:nil];
        if (!pak)
            return fail("Could not read startup.pak");
        Bytes title = texture(pak, 2048, 512);
        Bytes menu = texture(pak, 2048, 1024);
        Bytes ring = texture(pak, 1024, 1024);
        if (title.empty() || menu.empty() || ring.empty())
            return fail("Missing, truncated or unsupported menu textures in startup.pak");

        // Keep the menu's original byte-space colours throughout the blends.
        CIContext *ctx = [CIContext contextWithOptions:@{kCIContextWorkingColorSpace : NSNull.null}];
        if (!ctx)
            return fail("Could not create Core Image context");
        CIImage *small = icon(ctx, menu, title, true);
        CIImage *large = icon(ctx, menu, ring, false);
        NSMutableData *data = [NSMutableData data];
        auto dst = CGImageDestinationCreateWithData((__bridge CFMutableDataRef)data,
                                                    CFSTR("com.apple.icns"), 10, nullptr);
        if (!dst)
            return fail("Could not create ICNS destination");
        auto rgb = CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
        for (int points : {16, 32, 128, 256, 512})
            for (int k : {1, 2}) {
                int n = points * k;
                CIImage *image = scale(points < 128 ? small : large, double(n) / canvas);
                CGImageRef cg = [ctx createCGImage:image fromRect:CGRectMake(0, 0, n, n)
                                            format:kCIFormatRGBA8 colorSpace:rgb];
                if (!cg) {
                    CGColorSpaceRelease(rgb);
                    CFRelease(dst);
                    return fail("Could not render icon");
                }
                // ImageIO uses DPI to distinguish e.g. 16pt @2x from 32pt @1x.
                NSDictionary *dpi = @{(id)kCGImagePropertyDPIWidth : @(72 * k),
                                      (id)kCGImagePropertyDPIHeight : @(72 * k)};
                CGImageDestinationAddImage(dst, cg, (__bridge CFDictionaryRef)dpi);
                CGImageRelease(cg);
            }
        CGColorSpaceRelease(rgb);
        bool ok = CGImageDestinationFinalize(dst);
        CFRelease(dst);
        if (!ok || ![data writeToFile:@(out_icns.c_str()) atomically:YES])
            return fail("Could not write ICNS file");
        return true;
    }
}
