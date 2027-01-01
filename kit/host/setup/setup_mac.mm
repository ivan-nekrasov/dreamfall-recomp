#import <AppKit/AppKit.h>

#include "game_icon.h"
#include "setup.h"

#include "../../runtime/game_module.h"
#include "../../runtime/layout.h"
#include "game_config.h"
#include "version.h"

#include <fcntl.h>
#include <signal.h>
#include <stdio.h>
#include <sys/file.h>
#include <sys/sysctl.h>
#include <sys/xattr.h>
#include <unistd.h>

static NSString *T(NSString *english) {
    return NSLocalizedString(english, nil);
}
static NSString *GameName() {
    return NSBundle.mainBundle.localizedInfoDictionary[@"CFBundleName"] ?: NSBundle.mainBundle.infoDictionary[@"CFBundleName"];
}
static BOOL IsThisApp(NSURL *app) {
    return [[NSBundle bundleWithURL:app].bundleIdentifier isEqualToString:NSBundle.mainBundle.bundleIdentifier];
}
static NSURL *BuilderURL() {
    return [NSBundle.mainBundle.resourceURL URLByAppendingPathComponent:@"builder"];
}

// A download is quarantined file by file, and macOS stops the programs among them even in an app the
// player has approved. This app has been, or it would not run: the copy it makes of itself, or of its
// tools, goes without the mark. (Every way of copying carries it over, ditto --noqtn included.)
static BOOL CopyApproved(NSURL *from, NSURL *to, NSError **error) {
    NSFileManager *files = NSFileManager.defaultManager;
    if (![files copyItemAtURL:from toURL:to error:error])
        return NO;
    removexattr(to.fileSystemRepresentation, "com.apple.quarantine", XATTR_NOFOLLOW);
    for (NSURL *item in [files enumeratorAtURL:to includingPropertiesForKeys:nil options:0 errorHandler:nil])
        removexattr(item.fileSystemRepresentation, "com.apple.quarantine", XATTR_NOFOLLOW);
    return YES;
}

// ---------------------------------------------------------------- the Dock icon

__attribute__((weak)) bool game_icon_write(const std::string &, const std::string &, std::string *) {
    return false;
}

void game_icon_show() {
    @autoreleasepool {
        const std::string icon = host_layout().data_dir + "/icon.icns";
        std::string error;
        if (![NSFileManager.defaultManager fileExistsAtPath:@(icon.c_str())] &&
            !game_icon_write(host_layout().data_dir + "/game", icon, &error))
            return;
        NSImage *image = [[NSImage alloc] initWithContentsOfFile:@(icon.c_str())];
        if (image)
            [NSApplication sharedApplication].applicationIconImage = image;
    }
}

// ---------------------------------------------------------------- views

static NSTextField *Label(NSString *text, CGFloat size, NSFontWeight weight, NSColor *color) {
    NSTextField *label = [NSTextField wrappingLabelWithString:text];
    label.font = [NSFont systemFontOfSize:size weight:weight];
    label.textColor = color;
    label.alignment = NSTextAlignmentCenter;
    label.selectable = NO;
    return label;
}

static NSStackView *Column(NSArray<NSView *> *views, CGFloat spacing) {
    NSStackView *stack = [NSStackView stackViewWithViews:views];
    stack.orientation = NSUserInterfaceLayoutOrientationVertical;
    stack.alignment = NSLayoutAttributeCenterX;
    stack.spacing = spacing;
    return stack;
}

static NSImageView *Symbol(NSString *name, CGFloat size, NSColor *color) {
    NSImage *image = [NSImage imageWithSystemSymbolName:name accessibilityDescription:nil];
    NSImageView *view = [NSImageView imageViewWithImage:image];
    view.symbolConfiguration = [NSImageSymbolConfiguration configurationWithPointSize:size weight:NSFontWeightLight];
    view.contentTintColor = color;
    return view;
}

static NSString *Short(NSString *path) {
    return path.stringByAbbreviatingWithTildeInPath;
}

// A line of a list: a small symbol and a text beside it.
static NSStackView *Line(NSImageView *symbol, NSTextField *text) {
    text.alignment = NSTextAlignmentLeft;
    [symbol.widthAnchor constraintEqualToConstant:20].active = YES;
    NSStackView *line = [NSStackView stackViewWithViews:@[ symbol, text ]];
    line.alignment = NSLayoutAttributeFirstBaseline;
    line.spacing = 10;
    return line;
}

static NSStackView *Fact(NSString *symbol, NSString *text) {
    return Line(Symbol(symbol, 13, NSColor.secondaryLabelColor),
                Label(text, 12.5, NSFontWeightRegular, NSColor.secondaryLabelColor));
}

static NSStackView *List(NSArray<NSView *> *lines, CGFloat spacing) {
    NSStackView *list = Column(lines, spacing);
    list.alignment = NSLayoutAttributeLeading;
    return list;
}

// The whole window takes a drop; this is where it says so.
@interface DropZone : NSView
@property(nonatomic) BOOL lit;
@end
@implementation DropZone
- (void)setLit:(BOOL)lit {
    _lit = lit;
    self.needsDisplay = YES;
}
- (void)drawRect:(NSRect)rect {
    NSBezierPath *path = [NSBezierPath bezierPathWithRoundedRect:NSInsetRect(self.bounds, 1, 1) xRadius:18 yRadius:18];
    [[NSColor.labelColor colorWithAlphaComponent:self.lit ? 0.10 : 0.04] setFill];
    [path fill];
    const CGFloat dash[] = {6, 5};
    [path setLineDash:dash count:2 phase:0];
    path.lineWidth = 1.5;
    [(self.lit ? NSColor.controlAccentColor : NSColor.tertiaryLabelColor) setStroke];
    [path stroke];
}
@end

@interface SetupView : NSVisualEffectView
@property(nonatomic, copy) void (^dropped)(NSURL *url);
@property(nonatomic, copy) void (^hovering)(BOOL over);
@end
@implementation SetupView
- (NSURL *)fileIn:(id<NSDraggingInfo>)info {
    return [info.draggingPasteboard readObjectsForClasses:@[ NSURL.class ]
                                                  options:@{NSPasteboardURLReadingFileURLsOnlyKey : @YES}].firstObject;
}
- (NSDragOperation)draggingEntered:(id<NSDraggingInfo>)info {
    if (!self.dropped || ![self fileIn:info])
        return NSDragOperationNone;
    if (self.hovering)
        self.hovering(YES);
    return NSDragOperationCopy;
}
- (void)draggingExited:(id<NSDraggingInfo>)info {
    if (self.hovering)
        self.hovering(NO);
}
- (BOOL)performDragOperation:(id<NSDraggingInfo>)info {
    NSURL *file = [self fileIn:info]; // the installer's parts may come together: any leads to the others
    if (!self.dropped || !file)
        return NO;
    if (self.hovering)
        self.hovering(NO);
    self.dropped(file);
    return YES;
}
@end

// The Help menu: the port's page, and its form for problems with what is asked there first filled in.
// The browser opens; nothing is sent until the player sends it.
@interface HelpMenu : NSObject
@end
@implementation HelpMenu
- (void)project:(id)sender {
    [NSWorkspace.sharedWorkspace openURL:[NSURL URLWithString:@RECOMP_LAUNCHER_PROJECT]];
}
- (void)problem:(id)sender {
    char model[64] = "";
    size_t size = sizeof model;
    sysctlbyname("hw.model", model, &size, nullptr, 0);
    NSURLComponents *page = [NSURLComponents componentsWithString:@RECOMP_LAUNCHER_PROJECT "/issues/new"];
    page.queryItems = @[ [NSURLQueryItem
        queryItemWithName:@"body"
                    value:[NSString stringWithFormat:@"What happened, and where in the game:\n\n\n---\n%@ %s, %s, macOS %@\n"
                                                     @"The log is %@/last-run.log: look through it, then drag it here.\n",
                                                     GameName(), POP_RECOMP_VERSION, model,
                                                     NSProcessInfo.processInfo.operatingSystemVersionString,
                                                     Short(@(host_layout().data_dir.c_str()))]] ];
    [NSWorkspace.sharedWorkspace openURL:page.URL];
}
@end

static void AddHelp() {
    if (!*RECOMP_LAUNCHER_PROJECT)
        return;
    static HelpMenu *target = [HelpMenu new];
    NSMenu *help = [[NSMenu alloc] initWithTitle:T(@"Help")];
    [help addItemWithTitle:[NSString stringWithFormat:T(@"%@ on GitHub"), GameName()] action:@selector(project:)
             keyEquivalent:@""].target = target;
    [help addItemWithTitle:T(@"Report a Problem…") action:@selector(problem:) keyEquivalent:@""].target = target;
    NSMenuItem *item = [NSMenuItem new];
    item.submenu = help;
    [NSApp.mainMenu addItem:item];
    NSApp.helpMenu = help;
}

// ---------------------------------------------------------------- the builder's process

@interface Builder : NSObject
@property(nonatomic, copy) void (^message)(NSDictionary *line);
@property(nonatomic, copy) void (^ended)(void);
@property(nonatomic) BOOL again;
@property(nonatomic) NSSize screen; // in pixels
- (void)startWithSource:(NSURL *)source;
- (void)stop;
@end

// Everything here happens on the main thread, except copying the tools.
@implementation Builder {
    NSTask *_task;
    NSPipe *_input;
    NSURL *_tools;
    NSMutableData *_pending;
    id<NSObject> _activity;
    BOOL _stopped, _read, _exited, _finished;
}

- (void)startWithSource:(NSURL *)source {
    _pending = [NSMutableData data];
    _activity = [NSProcessInfo.processInfo
        beginActivityWithOptions:NSActivityUserInitiated | NSActivityIdleSystemSleepDisabled
                          reason:@"Building the game"];
    NSString *name = [NSString stringWithFormat:@"%s-tools-%@", RECOMP_GAME_ID, NSUUID.UUID.UUIDString];
    _tools = [NSURL fileURLWithPath:[NSTemporaryDirectory() stringByAppendingPathComponent:name]];
    NSURL *original = BuilderURL(), *tools = _tools;
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
        NSError *error = nil;
        const BOOL copied = CopyApproved(original, tools, &error);
        dispatch_async(dispatch_get_main_queue(), ^{
            if (copied && !self->_stopped && [self run:source])
                return;
            if (!copied)
                self.message(@{
                    @"error" : error.code == NSFileWriteOutOfSpaceError ? @"disk_full" : @"damaged_app",
                    @"detail" : error.localizedDescription ?: @""
                });
            [self finish];
        });
    });
}

- (BOOL)run:(NSURL *)source {
    NSString *tools = _tools.path;
    NSMutableArray *arguments = [@[
        @"-I", [tools stringByAppendingPathComponent:@"kit/builder/build_game.py"], @"--json",
        @"--game-dir", [tools stringByAppendingPathComponent:@"game"],
        @"--data", @(host_layout().data_dir.c_str()), @"--build-id", @(game_module_build_id()),
        @"--innoextract", [tools stringByAppendingPathComponent:@"tools/innoextract"]
    ] mutableCopy];
    if (self.screen.width > 0)
        [arguments addObjectsFromArray:@[
            @"--screen", [NSString stringWithFormat:@"%.0fx%.0f", self.screen.width, self.screen.height]
        ]];
    if (source)
        [arguments addObjectsFromArray:@[ @"--source", source.path ]];
    if (self.again)
        [arguments addObject:@"--force"];
    [arguments addObjectsFromArray:@[ @"--cc", [tools stringByAppendingPathComponent:@"tools/zig/zig"], @"cc" ]];
    _task = [NSTask new];
    _task.executableURL = [NSURL fileURLWithPath:[tools stringByAppendingPathComponent:@"tools/python/bin/python3"]];
    _task.arguments = arguments;
    _task.currentDirectoryURL = NSFileManager.defaultManager.temporaryDirectory;
    _input = [NSPipe pipe]; // it stops when this closes, however this process ends
    NSPipe *output = [NSPipe pipe];
    _task.standardInput = _input;
    _task.standardOutput = _task.standardError = output;
    __weak Builder *weak = self;
    output.fileHandleForReading.readabilityHandler = ^(NSFileHandle *handle) {
        NSData *data = handle.availableData;
        if (!data.length)
            handle.readabilityHandler = nil;
        dispatch_async(dispatch_get_main_queue(), ^{
            data.length ? [weak read:data] : [weak outputEnded];
        });
    };
    _task.terminationHandler = ^(NSTask *task) {
        dispatch_async(dispatch_get_main_queue(), ^{ [weak exited]; });
    };
    NSError *error = nil;
    if ([_task launchAndReturnError:&error])
        return YES;
    output.fileHandleForReading.readabilityHandler = nil;
    _task = nil;
    self.message(@{@"error" : @"damaged_app", @"detail" : error.localizedDescription});
    return NO;
}

- (void)read:(NSData *)data {
    [_pending appendData:data];
    for (;;) {
        NSRange end = [_pending rangeOfData:[NSData dataWithBytes:"\n" length:1] options:0
                                      range:NSMakeRange(0, _pending.length)];
        if (end.location == NSNotFound)
            return;
        [self line:[_pending subdataWithRange:NSMakeRange(0, end.location)]];
        [_pending replaceBytesInRange:NSMakeRange(0, end.location + 1) withBytes:nullptr length:0];
    }
}

- (void)line:(NSData *)data {
    id object = [NSJSONSerialization JSONObjectWithData:data options:0 error:nil];
    if (![object isKindOfClass:NSDictionary.class]) // a stray word of Python's, or of dyld's
        object = @{@"log" : [[NSString alloc] initWithData:data encoding:NSUTF8StringEncoding] ?: @""};
    self.message(object);
}

- (void)outputEnded {
    if (_pending.length)
        [self line:_pending];
    _pending.length = 0;
    _read = YES;
    if (_exited)
        [self finish];
}

- (void)exited {
    if (_task.terminationStatus)
        self.message(@{@"log" : [NSString stringWithFormat:@"the builder ended with %d", _task.terminationStatus]});
    _exited = YES;
    if (_read)
        [self finish];
}

- (void)stop {
    if (_stopped)
        return;
    _stopped = YES;
    if (!_task) // still copying: the copy's end finishes it
        return;
    [_task terminate];
    [_input.fileHandleForWriting closeFile];
    // It ends itself and its children within moments. If it cannot, it does not keep the app open.
    const pid_t group = _task.processIdentifier;
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 10 * NSEC_PER_SEC), dispatch_get_main_queue(), ^{
        if (self->_finished)
            return;
        killpg(group, SIGKILL);
        if (!self->_exited)
            kill(group, SIGKILL);
        [self finish];
    });
}

- (void)finish {
    if (_finished)
        return;
    _finished = YES;
    if (_activity)
        [NSProcessInfo.processInfo endActivity:_activity];
    _activity = nil;
    [NSFileManager.defaultManager removeItemAtURL:_tools error:nil];
    self.ended();
}
@end

// ---------------------------------------------------------------- the window

@interface Setup : NSObject <NSApplicationDelegate, NSWindowDelegate>
@property(nonatomic) SetupNeeds needs;
@property(nonatomic) int code;
@end

@implementation Setup {
    NSWindow *_window;
    SetupView *_view;
    NSView *_page;
    DropZone *_zone;
    Builder *_builder;
    NSProgressIndicator *_bar;
    NSTextField *_left;
    NSStackView *_steps;
    NSArray<NSString *> *_stepNames; // as the builder calls them, in order
    NSString *_step;
    BOOL _copying;                   // from a folder: nothing is unpacked
    NSTextView *_log;
    NSScrollView *_details;
    NSMutableString *_history;
    NSDate *_started;
    NSDictionary *_result;
    BOOL _stopping, _moving;
    BOOL _asked; // the player chose the game's files in this window
    BOOL _unfinished;
    NSArray<NSString *> *_languages; // of this copy of the game, by their codes
    NSString *_language;
}

- (void)applicationDidFinishLaunching:(NSNotification *)notification {
    _history = [NSMutableString stringWithFormat:@"%@ %s, build %s, %@\n", GameName(), POP_RECOMP_VERSION,
                                                 game_module_build_id(),
                                                 NSProcessInfo.processInfo.operatingSystemVersionString];
    [self makeMenu];
    _window = [[NSWindow alloc]
        initWithContentRect:NSMakeRect(0, 0, 640, 580)
                  styleMask:NSWindowStyleMaskTitled | NSWindowStyleMaskClosable | NSWindowStyleMaskMiniaturizable |
                            NSWindowStyleMaskFullSizeContentView
                    backing:NSBackingStoreBuffered
                      defer:NO];
    _window.title = GameName();
    _window.titleVisibility = NSWindowTitleHidden;
    _window.titlebarAppearsTransparent = YES;
    _window.movableByWindowBackground = YES;
    _window.delegate = self;
    _window.releasedWhenClosed = NO;
    _view = [SetupView new];
    _view.material = NSVisualEffectMaterialUnderWindowBackground;
    _view.blendingMode = NSVisualEffectBlendingModeBehindWindow;
    [_view registerForDraggedTypes:@[ NSPasteboardTypeFileURL ]];
    _window.contentView = _view;
    [NSLayoutConstraint activateConstraints:@[
        [_view.widthAnchor constraintEqualToConstant:640], [_view.heightAnchor constraintEqualToConstant:580]
    ]];
    __weak Setup *weak = self;
    _view.hovering = ^(BOOL over) {
        Setup *setup = weak;
        if (setup)
            setup->_zone.lit = over;
    };
    [_window center];
    [_window makeKeyAndOrderFront:nil];
    [NSApp activateIgnoringOtherApps:YES];
    const char *source = getenv("RECOMP_SETUP_SOURCE"); // tests: as if it had been dropped
    if (self.needs.files)
        [self showFiles];
    else if (!self.needs.error.empty())
        [self showError:@"failed" detail:@(self.needs.error.c_str())];
    else if (source && !setup_must_move())
        [self take:[NSURL fileURLWithPath:@(source)]];
    else
        [self next];
}

// The page for what is missing now.
- (void)next {
    const std::string &data = host_layout().data_dir;
    NSFileManager *files = NSFileManager.defaultManager;
    const bool taken = [files fileExistsAtPath:@((data + "/game/" RECOMP_EXECUTABLE).c_str())] ||
                       [files fileExistsAtPath:@((data + "/.game.old").c_str())]; // the builder puts it back
    if (setup_must_move()) {
        [self showMove];
    } else if (taken) { // only the code is missing: an update, or a first time that was broken off
        _unfinished = game_module_state() == GameModuleState::Missing;
        [self build:nil];
    } else if (!self.needs.source.empty()) {
        [self showFound];
    } else {
        [self showWelcome];
    }
}

- (void)makeMenu {
    NSMenu *bar = [NSMenu new], *app = [NSMenu new], *edit = [NSMenu new];
    [app addItemWithTitle:[NSString stringWithFormat:T(@"Hide %@"), GameName()] action:@selector(hide:) keyEquivalent:@"h"];
    [app addItem:NSMenuItem.separatorItem];
    [app addItemWithTitle:[NSString stringWithFormat:T(@"Quit %@"), GameName()] action:@selector(terminate:)
            keyEquivalent:@"q"];
    [app insertItemWithTitle:[NSString stringWithFormat:T(@"About %@"), GameName()]
                      action:@selector(orderFrontStandardAboutPanel:) keyEquivalent:@"" atIndex:0];
    edit.title = T(@"Edit");
    [edit addItemWithTitle:T(@"Copy") action:@selector(copy:) keyEquivalent:@"c"];
    [edit addItemWithTitle:T(@"Select All") action:@selector(selectAll:) keyEquivalent:@"a"];
    for (NSMenu *menu in @[ app, edit ]) {
        NSMenuItem *item = [NSMenuItem new];
        item.submenu = menu;
        [bar addItem:item];
    }
    NSApp.mainMenu = bar;
    AddHelp();
}

- (void)show:(NSView *)page accepting:(BOOL)accepting {
    __weak Setup *weak = self;
    _view.dropped = accepting ? ^(NSURL *url) { [weak take:url]; } : (void (^)(NSURL *))nil;
    [_page removeFromSuperview];
    _page = page;
    page.translatesAutoresizingMaskIntoConstraints = NO;
    [_view addSubview:page];
    [NSLayoutConstraint activateConstraints:@[
        [page.centerXAnchor constraintEqualToAnchor:_view.centerXAnchor],
        [page.centerYAnchor constraintEqualToAnchor:_view.centerYAnchor constant:6],
        [page.widthAnchor constraintEqualToConstant:520]
    ]];
}

- (NSButton *)button:(NSString *)title action:(SEL)action main:(BOOL)main {
    NSButton *button = [NSButton buttonWithTitle:title target:self action:action];
    button.controlSize = NSControlSizeLarge;
    if (main)
        button.keyEquivalent = @"\r";
    return button;
}

- (NSView *)heading {
    NSTextField *title = Label(@RECOMP_LAUNCHER_TITLE, 30, NSFontWeightRegular, NSColor.labelColor);
    NSFontDescriptor *serif = [title.font.fontDescriptor fontDescriptorWithDesign:NSFontDescriptorSystemDesignSerif];
    title.font = [NSFont fontWithDescriptor:serif size:30];
    return title;
}

// ---- pages

- (void)showMove {
    NSStackView *page = Column(@[
        [self heading], Symbol(@"folder.badge.plus", 54, NSColor.controlAccentColor),
        Label([NSString stringWithFormat:T(@"First, %@ goes to your Applications folder."), GameName()], 15,
              NSFontWeightRegular, NSColor.labelColor),
        [self button:T(@"Move to Applications") action:@selector(move:) main:YES]
    ], 24);
    [self show:page accepting:NO];
}

- (void)move:(NSButton *)sender {
    sender.enabled = NO;
    sender.title = T(@"Moving…");
    _moving = YES;
    NSFileManager *files = NSFileManager.defaultManager;
    NSURL *folder = [NSURL fileURLWithPath:@"/Applications" isDirectory:YES];
    if (![files isWritableFileAtPath:folder.path])
        folder = [files URLForDirectory:NSApplicationDirectory inDomain:NSUserDomainMask appropriateForURL:nil
                                 create:YES error:nil];
    if (!folder) {
        _moving = NO;
        [self showError:@"move_failed" detail:nil];
        return;
    }
    NSURL *place = [folder URLByAppendingPathComponent:[GameName() stringByAppendingPathExtension:@"app"]];
    NSURL *copy = [folder URLByAppendingPathComponent:[NSString stringWithFormat:@".%@.app", NSUUID.UUID.UUIDString]];
    NSURL *here = NSBundle.mainBundle.bundleURL;
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
        NSError *error = nil;
        NSURL *trashed = nil;
        // What is there goes only if it is this app, and only when the whole new one has arrived.
        const BOOL there = [files fileExistsAtPath:place.path];
        BOOL moved = (!there || IsThisApp(place)) && CopyApproved(here, copy, &error);
        if (moved && there)
            moved = [files trashItemAtURL:place resultingItemURL:&trashed error:&error];
        moved = moved && [files moveItemAtURL:copy toURL:place error:&error];
        if (!moved) {
            [files removeItemAtURL:copy error:nil];
            if (trashed)
                [files moveItemAtURL:trashed toURL:place error:nil];
        }
        dispatch_async(dispatch_get_main_queue(), ^{
            self->_moving = NO;
            if (self->_stopping)
                [NSApp replyToApplicationShouldTerminate:YES];
            else if (moved)
                [self open:place built:NO];
            else
                [self showError:@"move_failed" detail:error.localizedDescription];
        });
    });
}

// v0.1 put itself into the player's own Applications folder, where the Dock would go on finding it.
// It goes once the game is built for this one, which plays from /Applications.
- (void)retireOld {
    NSFileManager *files = NSFileManager.defaultManager;
    NSURL *here = NSBundle.mainBundle.bundleURL;
    NSURL *old = [[files.homeDirectoryForCurrentUser URLByAppendingPathComponent:@"Applications"]
        URLByAppendingPathComponent:here.lastPathComponent];
    if ([here.path hasPrefix:@"/Applications/"] && IsThisApp(old))
        [files trashItemAtURL:old resultingItemURL:nil error:nil];
}

// What is about to happen, before it does.
- (NSView *)facts {
    NSString *folder = Short(@(host_layout().data_dir.c_str()));
    return List(@[
        Fact(@"internaldrive",
             [NSString stringWithFormat:T(@"The game is copied to %@ and takes about %d GB."), folder, RECOMP_LAUNCHER_SIZE_GB]),
        Fact(@"lock", T(@"Your installer or folder is only read. Nothing in it is changed or deleted.")),
        Fact(@"cpu", T(@"Then its Windows code is translated for this Mac. That is a few minutes of hard work for the "
                       @"processor, once.")),
        Fact(@"wifi.slash", T(@"Nothing is downloaded and nothing is sent. It works without the internet."))
    ], 8);
}

- (void)showFound {
    NSString *folder = @(self.needs.source.c_str()).stringByDeletingLastPathComponent;
    NSTextField *path = Label(Short(folder), 13, NSFontWeightRegular, NSColor.secondaryLabelColor);
    NSStackView *buttons = [NSStackView stackViewWithViews:@[
        [self button:T(@"Choose Another…") action:@selector(choose:) main:NO],
        [self button:T(@"Use This Game") action:@selector(useFound:) main:YES]
    ]];
    buttons.spacing = 12;
    NSStackView *page = Column(@[
        [self heading], Symbol(@"folder", 46, NSColor.controlAccentColor),
        Label(T(@"Your game is already on this Mac"), 19, NSFontWeightMedium, NSColor.labelColor), path, [self facts],
        buttons
    ], 18);
    [page setCustomSpacing:6 afterView:page.views[2]];
    [self show:page accepting:YES];
}

- (void)useFound:(id)sender {
    [self take:[NSURL fileURLWithPath:@(self.needs.source.c_str())]];
}

- (void)showWelcome {
    NSTextField *lead = Label(T(@"Drop your GOG installer here"), 19, NSFontWeightMedium, NSColor.labelColor);
    NSTextField *more = Label(T(@"The setup file you downloaded from GOG, with its .bin file next to it,\nor a folder with the "
                                @"installed game."),
                              13, NSFontWeightRegular, NSColor.secondaryLabelColor);
    NSStackView *inside = Column(@[
        Symbol(@"arrow.down.circle", 46, NSColor.controlAccentColor), lead, more,
        [self button:T(@"Choose…") action:@selector(choose:) main:YES]
    ], 14);
    _zone = [DropZone new];
    inside.translatesAutoresizingMaskIntoConstraints = NO;
    [_zone addSubview:inside];
    [NSLayoutConstraint activateConstraints:@[
        [inside.centerXAnchor constraintEqualToAnchor:_zone.centerXAnchor],
        [inside.centerYAnchor constraintEqualToAnchor:_zone.centerYAnchor],
        [inside.widthAnchor constraintEqualToConstant:460],
        [_zone.widthAnchor constraintEqualToConstant:520],
        [_zone.heightAnchor constraintEqualToConstant:230]
    ]];
    NSButton *store = [NSButton buttonWithTitle:T(@"Don’t have it yet? Get the game on GOG") target:self
                                         action:@selector(openStore:)];
    store.bordered = NO;
    store.contentTintColor = NSColor.linkColor;
    [self show:Column(@[ [self heading], _zone, [self facts], store ], 18) accepting:YES];
}

- (void)choose:(id)sender {
    if (setup_must_move())
        return [self showMove];
    NSOpenPanel *panel = [NSOpenPanel openPanel];
    panel.canChooseDirectories = YES;
    panel.message = T(@"Choose the GOG installer (setup_….exe) or the folder with the installed game.");
    panel.prompt = T(@"Choose");
    [panel beginSheetModalForWindow:_window completionHandler:^(NSModalResponse response) {
        if (response == NSModalResponseOK)
            [self take:panel.URL];
    }];
}

- (void)openStore:(id)sender {
    [NSWorkspace.sharedWorkspace openURL:[NSURL URLWithString:@RECOMP_LAUNCHER_STORE_URL]];
}

- (void)showProgress {
    _bar = [NSProgressIndicator new];
    _bar.style = NSProgressIndicatorStyleBar;
    _bar.indeterminate = YES; // until the builder says how far it is
    [_bar startAnimation:nil];
    _bar.maxValue = 1;
    _steps = List(@[ Label(T(@"Getting ready"), 14, NSFontWeightRegular, NSColor.labelColor) ], 9);
    _stepNames = nil;
    _step = nil;
    _left = Label(@" ", 13, NSFontWeightRegular, NSColor.secondaryLabelColor);
    _left.font = [NSFont monospacedDigitSystemFontOfSize:13 weight:NSFontWeightRegular];
    _details = [NSTextView scrollableTextView];
    _log = (NSTextView *)_details.documentView;
    _log.editable = NO;
    _log.font = [NSFont monospacedSystemFontOfSize:11 weight:NSFontWeightRegular];
    _log.textContainerInset = NSMakeSize(8, 8);
    _log.string = _history;
    _details.wantsLayer = YES;
    _details.layer.cornerRadius = 10;
    _details.hidden = YES;
    NSButton *more = [NSButton buttonWithTitle:T(@"Show Details") target:self action:@selector(toggleDetails:)];
    more.bordered = NO;
    more.contentTintColor = NSColor.secondaryLabelColor;
    NSTextField *why = Label(_asked      ? T(@"You can go on using your Mac.")
                             : _unfinished ? T(@"The game’s files are already here. What is left is to build its code.")
                                           : T(@"This version of the app needs the game built again. Your saves and "
                                               @"settings stay as they are."),
                             13, NSFontWeightRegular, NSColor.secondaryLabelColor);
    NSStackView *page = Column(@[
        [self heading], why, _steps, _bar, _left, more, _details,
        [self button:T(@"Cancel") action:@selector(cancel:) main:NO]
    ], 14);
    [page setCustomSpacing:8 afterView:page.views[0]];
    [page setCustomSpacing:26 afterView:why];
    [page setCustomSpacing:22 afterView:_steps];
    [NSLayoutConstraint activateConstraints:@[
        [_steps.widthAnchor constraintEqualToConstant:420],
        [_bar.widthAnchor constraintEqualToConstant:420], [_details.widthAnchor constraintEqualToConstant:520],
        [_details.heightAnchor constraintEqualToConstant:150]
    ]];
    [self show:page accepting:NO];
}

- (void)toggleDetails:(NSButton *)sender {
    _details.hidden = !_details.hidden;
    sender.title = _details.hidden ? T(@"Show Details") : T(@"Hide Details");
    [_log scrollToEndOfDocument:nil];
}

- (void)showReady {
    game_icon_show();
    NSImageView *icon = [NSImageView imageViewWithImage:NSApp.applicationIconImage];
    [icon.widthAnchor constraintEqualToConstant:128].active = YES;
    [icon.heightAnchor constraintEqualToConstant:128].active = YES;
    NSStackView *buttons = [NSStackView stackViewWithViews:@[
        [self button:T(@"Show in Finder") action:@selector(showFolder:) main:NO],
        [self button:T(@"Play") action:@selector(play:) main:YES]
    ]];
    buttons.spacing = 12;
    NSStackView *page = Column(@[
        [self heading], icon,
        Label(T(@"Ready to play"), 19, NSFontWeightMedium, NSColor.labelColor), [self languagePicker],
        List(@[
            Fact(@"folder", [NSString stringWithFormat:T(@"The game, your saves and settings are in %@."),
                                                       Short(@(host_layout().data_dir.c_str()))]),
            Fact(@"trash", T(@"To see or remove them later, choose Game Files… in the app’s menu (⌘I), or hold ⌥ while opening the app.")),
            Fact(@"shippingbox", T(@"Once you have seen the game run, the installer can go.")),
            Fact(@"slider.horizontal.3", T(@"Press F10 in the game for picture settings."))
        ], 8),
        buttons
    ], 18);
    [self show:page accepting:NO];
    if (!NSApp.active)
        [NSApp requestUserAttention:NSInformationalRequest];
}

static NSRegularExpression *LanguageLines() {
    return [NSRegularExpression regularExpressionWithPattern:@"^(" RECOMP_LANGUAGE_KEYS ") \"(\\w*)\""
                                                     options:NSRegularExpressionAnchorsMatchLines
                                                       error:nil];
}

static unsigned long long SizeOf(NSURL *place) {
    unsigned long long total = 0;
    for (NSURL *item in [NSFileManager.defaultManager enumeratorAtURL:place
                                           includingPropertiesForKeys:@[ NSURLTotalFileAllocatedSizeKey ]
                                                              options:0
                                                         errorHandler:nil]) {
        NSNumber *size = nil;
        [item getResourceValue:&size forKey:NSURLTotalFileAllocatedSizeKey error:nil];
        total += size.unsignedLongLongValue;
    }
    return total;
}

- (NSURL *)data {
    return [NSURL fileURLWithPath:@(host_layout().data_dir.c_str()) isDirectory:YES];
}

// Where everything is and how to be rid of it, for as long as the app is there.
- (void)showFiles {
    [self readLanguages];
    NSString * (^size)(NSString *) = ^(NSString *name) {
        return [NSByteCountFormatter stringFromByteCount:SizeOf([self.data URLByAppendingPathComponent:name])
                                              countStyle:NSByteCountFormatterCountStyleFile];
    };
    NSStackView *buttons = [NSStackView stackViewWithViews:@[
        [self button:T(@"Remove…") action:@selector(remove:) main:NO],
        [self button:T(@"Replace…") action:@selector(choose:) main:NO],
        [self button:T(@"Show in Finder") action:@selector(showFolder:) main:NO],
        [self button:T(@"Done") action:@selector(cancel:) main:YES]
    ]];
    buttons.spacing = 12;
    NSStackView *page = Column(@[
        [self heading], Symbol(@"folder", 46, NSColor.controlAccentColor),
        Label(T(@"Everything is in one folder"), 19, NSFontWeightMedium, NSColor.labelColor),
        Label(Short(self.data.path), 13, NSFontWeightRegular, NSColor.secondaryLabelColor),
        List(@[
            Fact(@"opticaldisc", [NSString stringWithFormat:T(@"The game’s files: %@"), size(@"game")]),
            Fact(@"cpu", [NSString stringWithFormat:T(@"Its code, built for this Mac: %@"), size(@"bin")]),
            Fact(@"bookmark", [NSString stringWithFormat:T(@"Your saved games: %@"), size(@"saves")]),
            Fact(@"slider.horizontal.3", T(@"Your settings and the log of the last run"))
        ], 8),
        [self languagePicker],
        Label(T(@"Replace puts in another copy of the game, for example one in another language. Saves and settings stay."),
              12, NSFontWeightRegular, NSColor.tertiaryLabelColor),
        buttons
    ], 18);
    [page setCustomSpacing:6 afterView:page.views[2]];
    [self show:page accepting:NO];
}

// Every other running copy: the game itself, while it is played.
- (NSArray<NSRunningApplication *> *)others {
    NSMutableArray *others = [NSMutableArray array];
    for (NSRunningApplication *app in
         [NSRunningApplication runningApplicationsWithBundleIdentifier:NSBundle.mainBundle.bundleIdentifier])
        if (app.processIdentifier != getpid())
            [others addObject:app];
    return others;
}

- (void)remove:(id)sender {
    const BOOL playing = self.others.count > 0;
    NSAlert *alert = [NSAlert new];
    alert.messageText = [NSString stringWithFormat:playing ? T(@"Quit %@ and remove it from this Mac?")
                                                           : T(@"Remove %@ from this Mac?"), GameName()];
    alert.informativeText = [(playing ? [T(@"What you have not saved in the game will be lost.") stringByAppendingString:@" "] : @"")
        stringByAppendingString:T(@"The app and the game’s files go to the Trash. Empty it to free the space. Your GOG "
                                  @"installer is not touched.")];
    alert.showsSuppressionButton = YES;
    alert.suppressionButton.title = T(@"Keep my saves and settings");
    alert.suppressionButton.state = NSControlStateValueOn;
    NSButton *cancel = [alert addButtonWithTitle:T(@"Cancel")];
    NSButton *go = [alert addButtonWithTitle:playing ? T(@"Quit and Remove") : T(@"Remove")];
    cancel.keyEquivalent = @"\r";
    go.keyEquivalent = @"";
    go.hasDestructiveAction = YES;
    [alert beginSheetModalForWindow:_window completionHandler:^(NSModalResponse answer) {
        if (answer != NSAlertSecondButtonReturn)
            return;
        for (NSRunningApplication *app in self.others)
            [app terminate];
        [self removeKeepingSaves:alert.suppressionButton.state == NSControlStateValueOn tries:60];
    }];
}

- (void)removeKeepingSaves:(BOOL)keeping tries:(int)tries {
    NSFileManager *files = NSFileManager.defaultManager;
    const BOOL installed = [files fileExistsAtPath:self.data.path]; // the page opens before that, too
    // The same lock as the game's and the builder's: nothing is taken from under either.
    const int lock =
        installed ? open((host_layout().data_dir + "/.build.lock").c_str(), O_CREAT | O_RDWR | O_CLOEXEC, 0644) : -1;
    if (installed && (lock < 0 || flock(lock, LOCK_EX | LOCK_NB) != 0)) {
        if (lock >= 0)
            close(lock);
        if (tries > 0) // the game is on its way out
            dispatch_after(dispatch_time(DISPATCH_TIME_NOW, NSEC_PER_SEC / 4), dispatch_get_main_queue(),
                           ^{ [self removeKeepingSaves:keeping tries:tries - 1]; });
        else
            [self tell:T(@"The game did not quit, so nothing was removed. Quit it and try again.")];
        return;
    }
    NSError *error = nil;
    NSSet *kept = keeping ? [NSSet setWithArray:@[ @"saves", @"prefs.dat", @"mod-settings.json" ]] : [NSSet set];
    for (NSURL *item in installed ? [files contentsOfDirectoryAtURL:self.data includingPropertiesForKeys:nil options:0
                                                             error:&error] : @[])
        if (!error && ![kept containsObject:item.lastPathComponent])
            [files trashItemAtURL:item resultingItemURL:nil error:&error];
    if (lock >= 0)
        close(lock);
    if (!error && !keeping && installed)
        [files removeItemAtURL:self.data error:&error]; // empty by now
    if (!error && !setup_must_move())
        [files trashItemAtURL:NSBundle.mainBundle.bundleURL resultingItemURL:nil error:&error];
    if (error)
        [self tell:error.localizedDescription];
    else
        [NSApp terminate:nil];
}

- (void)tell:(NSString *)text {
    NSAlert *alert = [NSAlert new];
    alert.messageText = text;
    [alert beginSheetModalForWindow:_window completionHandler:nil];
}

// What the builder found in this copy, and what the game is set to.
- (void)readLanguages {
    NSData *data = [NSData dataWithContentsOfURL:[self.data URLByAppendingPathComponent:@"languages.json"]];
    id list = data ? [NSJSONSerialization JSONObjectWithData:data options:0 error:nil] : nil;
    _languages = [list isKindOfClass:NSArray.class] ? list : nil;
    NSString *text = [NSString stringWithContentsOfURL:[self.data URLByAppendingPathComponent:@RECOMP_LANGUAGE_FILE]
                                              encoding:NSISOLatin1StringEncoding
                                                 error:nil];
    NSTextCheckingResult *line = text ? [LanguageLines() firstMatchInString:text options:0
                                                                      range:NSMakeRange(0, text.length)] : nil;
    if (!line)
        _languages = nil;
    else
        _language = [text substringWithRange:[line rangeAtIndex:2]];
}

- (NSView *)languagePicker {
    NSPopUpButton *language = [NSPopUpButton new];
    for (NSString *code in _languages) {
        NSString *name = [NSLocale.currentLocale localizedStringForLanguageCode:code] ?: code;
        [language addItemWithTitle:[[name substringToIndex:1].localizedUppercaseString
                                       stringByAppendingString:[name substringFromIndex:1]]];
        language.lastItem.representedObject = code;
        if ([code isEqualToString:_language])
            [language selectItem:language.lastItem];
    }
    language.target = self;
    language.action = @selector(speak:);
    NSStackView *picker = [NSStackView
        stackViewWithViews:@[ Label(T(@"Language of the game"), 13, NSFontWeightRegular, NSColor.labelColor), language ]];
    picker.hidden = _languages.count < 2;
    return picker;
}

// The game's own options change the voices at best, so its settings file is written here.
- (void)speak:(NSPopUpButton *)sender {
    _language = sender.selectedItem.representedObject;
    NSURL *file = [self.data URLByAppendingPathComponent:@RECOMP_LANGUAGE_FILE];
    NSMutableString *text = [NSMutableString stringWithContentsOfURL:file encoding:NSISOLatin1StringEncoding error:nil];
    if (!text) {
        [self tell:T(@"The language could not be changed.")];
        return;
    }
    NSRegularExpression *codes = LanguageLines();
    [codes replaceMatchesInString:text options:0 range:NSMakeRange(0, text.length)
                     withTemplate:[NSString stringWithFormat:@"$1 \"%@\"", _language]];
    NSError *error = nil;
    if (![text writeToURL:file atomically:YES encoding:NSISOLatin1StringEncoding error:&error])
        [self tell:error.localizedDescription ?: T(@"The language could not be changed.")];
}

- (void)showFolder:(id)sender {
    [NSWorkspace.sharedWorkspace openURL:[NSURL fileURLWithPath:@(host_layout().data_dir.c_str())]];
}

- (NSString *)explain:(NSString *)code detail:(NSString *)detail {
    NSDictionary *known = @{
        @"wrong_version" : [NSString stringWithFormat:T(@"This is another version of the game. This one is needed: %s."), RECOMP_LAUNCHER_EDITION],
        @"incomplete" : T(@"Some of the game’s files are missing."),
        @"missing_part" : T(@"The installer’s .bin file is missing or cannot be read. It has to be next to the setup file, and "
                            @"%@ has to be allowed to read that folder (System Settings → Privacy & Security → Files & "
                            @"Folders)."),
        @"not_an_installer" : T(@"This is not a GOG installer. Drop the setup file or a folder with the installed game."),
        @"no_game_there" : T(@"The game is not in there."),
        @"not_found" : T(@"The file is no longer there."),
        @"damaged_installer" : T(@"The installer is damaged. Download it from GOG again."),
        @"disk_full" : T(@"The disk is full. Free up a few gigabytes and try again."),
        @"no_space" : T(@"There is not enough free space on this Mac. Free up %@ GB more and try again."),
        @"already_running" : T(@"The game is running, or being built by another copy of this app. Quit it and try again."),
        @"damaged_app" : T(@"This copy of the app is damaged. Download it again."),
        @"move_failed" : T(@"The app could not be moved. Drag it to the Applications folder yourself.")
    };
    NSString *text = known[code] ?: T(@"Something went wrong while the game was being built.");
    if (![text containsString:@"%@"])
        return text;
    return [text stringByReplacingOccurrencesOfString:@"%@"
                                           withString:[code isEqualToString:@"no_space"] ? detail ?: @"" : GameName()];
}

- (void)showError:(NSString *)code detail:(NSString *)detail {
    [self log:[NSString stringWithFormat:@"error: %@ %@", code, detail ?: @""]];
    NSStackView *buttons = [NSStackView stackViewWithViews:@[
        [self button:T(@"Copy Details") action:@selector(copyDetails:) main:NO],
        [self button:T(@"Choose the Game…") action:@selector(choose:) main:NO],
        [self button:T(@"Try Again") action:@selector(retry:) main:YES]
    ]];
    buttons.spacing = 12;
    NSStackView *page = Column(@[
        [self heading], Symbol(@"exclamationmark.triangle", 50, NSColor.systemOrangeColor),
        Label([self explain:code detail:detail], 15, NSFontWeightRegular, NSColor.labelColor), buttons
    ], 22);
    [self show:page accepting:!setup_must_move()];
}

- (void)copyDetails:(id)sender {
    [NSPasteboard.generalPasteboard clearContents];
    // Good for a bug report: no folder names with the player's own name in them.
    [NSPasteboard.generalPasteboard setString:[_history stringByReplacingOccurrencesOfString:NSHomeDirectory() withString:@"~"]
                                      forType:NSPasteboardTypeString];
}

- (void)retry:(id)sender {
    [self next];
}

// ---- building

- (void)log:(NSString *)line {
    [_history appendFormat:@"%@\n", line];
    [_log.textStorage appendAttributedString:[[NSAttributedString alloc]
                                                 initWithString:[line stringByAppendingString:@"\n"]
                                                     attributes:@{NSFontAttributeName : _log.font ?: [NSFont systemFontOfSize:11],
                                                                  NSForegroundColorAttributeName : NSColor.labelColor}]];
    [_log scrollToEndOfDocument:nil];
}

- (void)take:(NSURL *)source {
    _asked = YES;
    [self build:source];
}

- (void)build:(NSURL *)source {
    _started = NSDate.date;
    _result = nil;
    _stopping = NO;
    NSNumber *folder = nil;
    [source getResourceValue:&folder forKey:NSURLIsDirectoryKey error:nil];
    _copying = folder.boolValue || [source.lastPathComponent.lowercaseString isEqualToString:@RECOMP_EXECUTABLE];
    [self showProgress];
    _builder = [Builder new];
    _builder.again = self.needs.again;
    NSScreen *screen = _window.screen ?: NSScreen.mainScreen;
    _builder.screen = [screen convertRectToBacking:screen.frame].size;
    __weak Setup *weak = self;
    _builder.message = ^(NSDictionary *line) { [weak heard:line]; };
    _builder.ended = ^{ [weak builderEnded]; };
    [_builder startWithSource:source];
}

- (NSString *)nameOf:(NSString *)step {
    NSDictionary *names = @{
        @"unpack" : _copying ? T(@"Copy the game") : T(@"Unpack the game from the installer"),
        @"check" : T(@"Check that it is the right version"),
        @"translate" : T(@"Translate the game’s Windows code"),
        @"compile" : T(@"Build the game for Apple silicon"),
        @"finish" : T(@"Put everything in place")
    };
    return names[step] ?: step;
}

// What is done, what is going on and what is still to come.
- (void)drawSteps:(NSString *)detail {
    NSMutableArray *lines = [NSMutableArray array];
    const NSUInteger now = [_stepNames indexOfObject:_step];
    for (NSUInteger i = 0; i < _stepNames.count; ++i) {
        NSString *text = [self nameOf:_stepNames[i]];
        // The compiler counts its files; the numbers need no translation.
        NSArray *count = [detail componentsSeparatedByString:@" "];
        if (i == now && count.count >= 3)
            text = [text stringByAppendingFormat:@" · %@/%@", count[0], count[2]];
        NSImageView *symbol = i < now    ? Symbol(@"checkmark.circle.fill", 15, NSColor.systemGreenColor)
                              : i == now ? Symbol(@"circle.dotted", 15, NSColor.controlAccentColor)
                                         : Symbol(@"circle", 15, NSColor.tertiaryLabelColor);
        NSTextField *label = Label(text, 14, i == now ? NSFontWeightSemibold : NSFontWeightRegular,
                                   i > now ? NSColor.tertiaryLabelColor : NSColor.labelColor);
        [lines addObject:Line(symbol, label)];
    }
    [_steps setViews:lines inGravity:NSStackViewGravityLeading];
}

- (void)heard:(NSDictionary *)line {
    if (line[@"log"])
        [self log:line[@"log"]];
    if (line[@"error"] || line[@"done"])
        _result = line;
    if (line[@"languages"]) {
        _languages = line[@"languages"];
        _language = line[@"language"];
    }
    if (line[@"steps"])
        _stepNames = line[@"steps"];
    if (!line[@"step"])
        return;
    if (![_step isEqualToString:line[@"step"]]) {
        _step = line[@"step"];
        [self log:[self nameOf:_step]];
    }
    [self drawSteps:line[@"detail"]];
    const double progress = [line[@"progress"] doubleValue], spent = -_started.timeIntervalSinceNow;
    if (progress > 0)
        _bar.indeterminate = NO;
    _bar.doubleValue = progress;
    if (progress > 0.04 && spent > 5) {
        const int minutes = int(spent / progress * (1 - progress) / 60 + 0.7);
        _left.stringValue = minutes > 1    ? [NSString stringWithFormat:T(@"About %d minutes left"), minutes]
                            : minutes == 1 ? T(@"About a minute left")
                                           : T(@"Less than a minute left");
    }
}

- (void)builderEnded {
    _builder = nil;
    if (_stopping)
        [NSApp replyToApplicationShouldTerminate:YES];
    else if (_result[@"done"]) {
        [self retireOld];
        // After an update there is nothing to read: straight into the game.
        _asked || _unfinished ? [self showReady] : [self play:nil];
    } else
        [self showError:_result[@"error"] ?: @"failed" detail:_result[@"detail"]];
}

- (void)cancel:(id)sender {
    [NSApp terminate:nil];
}

- (NSApplicationTerminateReply)applicationShouldTerminate:(NSApplication *)sender {
    if (!_builder && !_moving)
        return NSTerminateNow;
    _stopping = YES; // the builder tidies up first; a move is completed
    [_builder stop];
    // A copy from a disk that no longer answers must not keep the app open.
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 20 * NSEC_PER_SEC), dispatch_get_main_queue(), ^{
        [NSApp replyToApplicationShouldTerminate:YES];
    });
    return NSTerminateLater;
}

- (BOOL)applicationShouldTerminateAfterLastWindowClosed:(NSApplication *)sender {
    return YES;
}

- (void)play:(NSButton *)sender {
    sender.enabled = NO;
    [self open:NSBundle.mainBundle.bundleURL built:YES];
}

// A fresh process: SDL wants an application object of its own.
- (void)open:(NSURL *)app built:(BOOL)built {
    NSWorkspaceOpenConfiguration *configuration = [NSWorkspaceOpenConfiguration configuration];
    configuration.createsNewApplicationInstance = YES;
    NSMutableDictionary *environment = [NSMutableDictionary dictionary];
    if (built) // should it not load even now, the player is told (main.cpp)
        environment[@"RECOMP_SETUP_DONE"] = @"1";
    environment[@"RECOMP_DATA_DIR"] = NSProcessInfo.processInfo.environment[@"RECOMP_DATA_DIR"];
    configuration.environment = environment;
    [NSWorkspace.sharedWorkspace openApplicationAtURL:app configuration:configuration
                                    completionHandler:^(NSRunningApplication *running, NSError *error) {
        dispatch_async(dispatch_get_main_queue(), ^{
            if (running)
                exit(0);
            if (built)
                [self showReady]; // whose button tries again
            else
                [self showError:@"move_failed" detail:error.localizedDescription];
        });
    }];
}
@end

// Another instance of the app, with something to show in its window.
static void Open(NSString *variable, NSString *value, dispatch_semaphore_t started) {
    NSWorkspaceOpenConfiguration *configuration = [NSWorkspaceOpenConfiguration configuration];
    configuration.createsNewApplicationInstance = YES;
    NSMutableDictionary *environment = [@{variable : value} mutableCopy];
    environment[@"RECOMP_DATA_DIR"] = NSProcessInfo.processInfo.environment[@"RECOMP_DATA_DIR"];
    configuration.environment = environment;
    [NSWorkspace.sharedWorkspace openApplicationAtURL:NSBundle.mainBundle.bundleURL configuration:configuration
                                    completionHandler:^(NSRunningApplication *, NSError *) {
        if (started)
            dispatch_semaphore_signal(started);
    }];
}

void setup_repair(const std::string &error) {
    @autoreleasepool {
        dispatch_semaphore_t started = dispatch_semaphore_create(0);
        Open(@"RECOMP_SETUP_ERROR", @(error.c_str()), started);
        dispatch_semaphore_wait(started, dispatch_time(DISPATCH_TIME_NOW, 10 * NSEC_PER_SEC));
    }
}

@interface FilesMenu : NSObject
@end
@implementation FilesMenu
- (void)open:(id)sender {
    Open(@"RECOMP_SETUP_PAGE", @"files", nil);
}
@end

void setup_add_menu() {
    @autoreleasepool {
        static FilesMenu *target = [FilesMenu new];
        NSMenu *menu = NSApp.mainMenu.itemArray.firstObject.submenu;
        NSMenuItem *item = [[NSMenuItem alloc] initWithTitle:T(@"Game Files…") action:@selector(open:) keyEquivalent:@"i"];
        item.target = target;
        [menu insertItem:item atIndex:MIN(1, menu.numberOfItems)]; // below About
        AddHelp();
    }
}

bool setup_wants_files() {
    const char *page = getenv("RECOMP_SETUP_PAGE");
    return (page && !strcmp(page, "files")) ||
           (CGEventSourceFlagsState(kCGEventSourceStateCombinedSessionState) & kCGEventFlagMaskAlternate);
}

bool setup_must_move() {
    @autoreleasepool {
        NSURL *app = NSBundle.mainBundle.bundleURL;
        NSNumber *readOnly = nil;
        [app getResourceValue:&readOnly forKey:NSURLVolumeIsReadOnlyKey error:nil];
        return readOnly.boolValue || [app.path containsString:@"/AppTranslocation/"];
    }
}

int setup_run(const SetupNeeds &needs) {
    @autoreleasepool {
        NSApplication *app = NSApplication.sharedApplication;
        app.activationPolicy = NSApplicationActivationPolicyRegular;
        static Setup *setup = [Setup new]; // the delegate is not retained
        setup.needs = needs;
        app.delegate = setup;
        [app run];
    }
    return 0;
}
