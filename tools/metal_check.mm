// Compile Metal sources with the system compiler: metal_check <files>. Prints failures and a count.
#import <Metal/Metal.h>
int main(int n, char **v) { @autoreleasepool {
    id<MTLDevice> d = MTLCreateSystemDefaultDevice(); int ok = 0, bad = 0;
    for (int i = 1; i < n; ++i) {
        NSError *e = nil; NSString *s = [NSString stringWithContentsOfFile:@(v[i]) encoding:NSUTF8StringEncoding error:&e];
        id<MTLLibrary> l = s ? [d newLibraryWithSource:s options:nil error:&e] : nil;
        if (l && l.functionNames.count) ++ok; else { ++bad; printf("%s: %s\n", v[i], e.localizedDescription.UTF8String); }
    }
    printf("metal: %d compiled, %d failed\n", ok, bad); return bad != 0;
} }
