/**
 * Even Realities G2 Hardware Driver.
 *
 * Implements real hardware ergonomics from @evenrealities/even_hub_sdk:
 * - Zero-login user identity via bridge.getUserInfo()
 * - Posture awareness via onLaunchSource ('appMenu' | 'glassesMenu')
 * - Glasses-off handoff via onDeviceStatusChanged (isWearing / isInCase / batteryLevel)
 * - 3 brightness-tiered text containers (textColor 2 / 4 / 3) + action list + native MenuContainerProperty
 * - Anti-flicker incremental updates via textContainerUpgrade() when card/mode hasn't changed
 * - Real hardware gestures: SCROLL_TOP / SCROLL_BOTTOM, CLICK, DOUBLE_CLICK, LONG_PRESS / LONG_PRESS_RELEASE
 * - Self-voice filtering via AudioSpeakerRole.Self (dropping AudioSpeakerRole.Other)
 */
import {
  AudioInputSource,
  AudioSpeakerRole,
  CreateStartUpPageContainer,
  DeviceConnectType,
  DeviceStatus,
  EvenAppBridge,
  EvenHubEvent,
  LaunchSource,
  ListContainerProperty,
  ListItemContainerProperty,
  MenuContainerProperty,
  MenuItemProperty,
  OsEventTypeList,
  RebuildPageContainer,
  TextContainerProperty,
  TextContainerUpgrade,
  waitForEvenAppBridge,
} from "@evenrealities/even_hub_sdk";

export interface G2RenderFrame {
  signature: string;
  eyebrow: string;
  clock: string;
  headline: string;
  context: string;
  statusNote: string;
  actions: string[];
  focusMode: boolean;
}

export interface G2Callbacks {
  onTap: () => Promise<void>;
  onDoubleTap: () => Promise<void>;
  onSwitchCard: (delta: number) => Promise<void>;
  onLongPressStart: () => Promise<void>;
  onLongPressRelease: () => Promise<void>;
  onMenuAction: (itemId: number) => Promise<void>;
  onAudioPcm: (pcm: Uint8Array) => void;
  onDeviceChange: (status: { isWearing?: boolean; isInCase?: boolean; batteryLevel?: number; connectType: string }) => void;
  onLaunchSource: (source: LaunchSource) => void;
}

export const G2_MENU_IDS = {
  FOCUS_MODE: 1,
  CHECK_TEAM: 2,
  UNDO_LAST: 3,
  SNOOZE_1H: 4,
} as const;

export class G2HardwareDriver {
  public bridge: EvenAppBridge | null = null;
  public launchSource: LaunchSource | null = null;
  public deviceConnected = false;
  public isWearing = true;
  public batteryLevel = -1;

  private startupRendered = false;
  private lastSignature = "";
  private lastEyebrow = "";
  private lastContext = "";

  async detect(): Promise<EvenAppBridge | null> {
    // Only bind the native Even Hub bridge when actually running inside the Even App WebView.
    // Outside Even App (standard browsers), waitForEvenAppBridge() resolves a no-op singleton after 100ms.
    const inEvenWebView = Boolean((window as any).flutter_inappwebview?.callHandler);
    if (!inEvenWebView) {
      this.bridge = null;
      return null;
    }
    this.bridge = await new Promise((resolve) => {
      let done = false;
      const t = window.setTimeout(() => {
        if (!done) {
          done = true;
          resolve(null);
        }
      }, 900);
      waitForEvenAppBridge()
        .then((b) => {
          if (!done) {
            done = true;
            window.clearTimeout(t);
            resolve(b);
          }
        })
        .catch(() => {
          if (!done) {
            done = true;
            window.clearTimeout(t);
            resolve(null);
          }
        });
    });
    return this.bridge;
  }

  async resolveUserWorkspace(): Promise<{ workspaceId: string; displayName: string } | null> {
    if (!this.bridge) return null;
    try {
      const user = await this.bridge.getUserInfo();
      if (user && user.uid) {
        const wsId = `even_${user.uid}`;
        try {
          await this.bridge.setLocalStorage("headsup_workspace_id", wsId);
        } catch {
          // ignore storage errors
        }
        return { workspaceId: wsId, displayName: user.name ? `${user.name}'s Team` : "My Team" };
      }
    } catch {
      // ignore
    }
    return null;
  }

  bind(callbacks: G2Callbacks): void {
    if (!this.bridge) return;

    this.bridge.onLaunchSource((src) => {
      this.launchSource = src;
      callbacks.onLaunchSource(src);
    });

    this.bridge.onDeviceStatusChanged((st: DeviceStatus) => {
      this.deviceConnected = st.connectType === DeviceConnectType.Connected;
      if (st.isInCase === true) this.isWearing = false;
      else if (st.isWearing !== undefined) this.isWearing = st.isWearing;
      if (st.batteryLevel !== undefined) this.batteryLevel = st.batteryLevel;
      callbacks.onDeviceChange({
        isWearing: st.isWearing,
        isInCase: st.isInCase,
        batteryLevel: st.batteryLevel,
        connectType: st.connectType,
      });
    });

    this.bridge.onEvenHubEvent(async (event: EvenHubEvent) => {
      // 1. Audio PCM frames (filter out explicitly classified Other speaker when wearing glasses)
      if (event.audioEvent?.audioPcm) {
        if (event.audioEvent.speakerRole === AudioSpeakerRole.Other) {
          return;
        }
        callbacks.onAudioPcm(event.audioEvent.audioPcm);
        return;
      }

      // 2. Native contextual menu items
      if (event.menuItemClickEvent?.itemID) {
        await callbacks.onMenuAction(event.menuItemClickEvent.itemID);
        return;
      }

      // 3. Real push-to-talk long press & release (right temple, left temple, or R1 ring)
      const evType =
        event.sysEvent?.eventType ?? event.listEvent?.eventType ?? event.textEvent?.eventType;
      if (evType === OsEventTypeList.LONG_PRESS_EVENT) {
        await callbacks.onLongPressStart();
        return;
      }
      if (evType === OsEventTypeList.LONG_PRESS_RELEASE_EVENT) {
        await callbacks.onLongPressRelease();
        return;
      }

      // 4. Card switching via swipe/scroll
      if (evType === OsEventTypeList.SCROLL_TOP_EVENT) {
        await callbacks.onSwitchCard(-1);
        return;
      }
      if (evType === OsEventTypeList.SCROLL_BOTTOM_EVENT) {
        await callbacks.onSwitchCard(1);
        return;
      }

      // 5. Double tap (Dismiss / Undo / Cancel voice)
      if (evType === OsEventTypeList.DOUBLE_CLICK_EVENT) {
        await callbacks.onDoubleTap();
        return;
      }

      // 6. Primary action list click
      if (event.listEvent && evType === OsEventTypeList.CLICK_EVENT) {
        const idx = event.listEvent.currentSelectItemIndex ?? 0;
        if (idx === 0) await callbacks.onTap();
        else if (idx === 1) await callbacks.onLongPressStart();
        else await callbacks.onDoubleTap();
      }
    });
  }

  async startGlassesMic(): Promise<boolean> {
    if (!this.bridge || !this.startupRendered) return false;
    try {
      return Boolean(await this.bridge.audioControl(true, AudioInputSource.Glasses));
    } catch {
      return false;
    }
  }

  async stopGlassesMic(): Promise<void> {
    if (!this.bridge) return;
    try {
      await this.bridge.audioControl(false);
    } catch {
      // ignore
    }
  }

  async closeGlassesPage(): Promise<void> {
    if (!this.bridge) return;
    try {
      await this.bridge.shutDownPageContainer(1);
    } catch {
      // ignore
    }
  }

  async render(frame: G2RenderFrame): Promise<void> {
    if (!this.bridge || !this.isWearing) return;

    const topLine = `${frame.eyebrow}   ${frame.clock}`.slice(0, 56);
    const contextLine = frame.statusNote
      ? `${frame.statusNote} · ${frame.context}`.slice(0, 92)
      : frame.context.slice(0, 92);

    // Anti-flicker fast path: if the same card & mode are on screen, only upgrade changed text containers!
    if (this.startupRendered && this.lastSignature === frame.signature) {
      try {
        if (topLine !== this.lastEyebrow) {
          await this.bridge.textContainerUpgrade(
            new TextContainerUpgrade({
              containerID: 1,
              containerName: "ceo-eyebrow",
              content: topLine,
              textColor: 2,
            })
          );
          this.lastEyebrow = topLine;
        }
        if (contextLine !== this.lastContext) {
          await this.bridge.textContainerUpgrade(
            new TextContainerUpgrade({
              containerID: 3,
              containerName: "ceo-context",
              content: contextLine,
              textColor: 3,
            })
          );
          this.lastContext = contextLine;
        }
      } catch (err) {
        console.warn("G2 incremental upgrade error:", err);
      }
      return;
    }

    // Full page build with 3 brightness-tiered text containers (2 / 4 / 3), action list, and native contextual menu
    const eyebrowBox = new TextContainerProperty({
      containerID: 1,
      containerName: "ceo-eyebrow",
      xPosition: 0,
      yPosition: 4,
      width: 576,
      height: 28,
      content: topLine,
      textColor: 2,
      isEventCapture: 0,
    });

    const headlineBox = new TextContainerProperty({
      containerID: 2,
      containerName: "ceo-headline",
      xPosition: 0,
      yPosition: 34,
      width: 576,
      height: 52,
      content: frame.headline.slice(0, 76),
      textColor: 4,
      isEventCapture: 0,
    });

    const contextBox = new TextContainerProperty({
      containerID: 3,
      containerName: "ceo-context",
      xPosition: 0,
      yPosition: 90,
      width: 576,
      height: 56,
      content: contextLine,
      textColor: 3,
      isEventCapture: 0,
    });

    const listBox = new ListContainerProperty({
      containerID: 4,
      containerName: "ceo-actions",
      xPosition: 0,
      yPosition: 152,
      width: 576,
      height: 132,
      isEventCapture: 1,
      itemContainer: new ListItemContainerProperty({
        itemCount: frame.actions.length,
        itemWidth: 280,
        itemName: frame.actions,
        isItemSelectBorderEn: 1,
      }),
    });

    const menuObject = new MenuContainerProperty({
      menuItems: [
        new MenuItemProperty({ itemID: G2_MENU_IDS.FOCUS_MODE, itemName: frame.focusMode ? "End Focus Mode" : "Focus Mode" }),
        new MenuItemProperty({ itemID: G2_MENU_IDS.CHECK_TEAM, itemName: "Check Team Now" }),
        new MenuItemProperty({ itemID: G2_MENU_IDS.UNDO_LAST, itemName: "Undo Last Action" }),
        new MenuItemProperty({ itemID: G2_MENU_IDS.SNOOZE_1H, itemName: "Snooze 1 Hour" }),
      ],
    });

    const payload = {
      containerTotalNum: 4,
      textObject: [eyebrowBox, headlineBox, contextBox],
      listObject: [listBox],
      imageObject: [],
      menuObject,
    };

    try {
      if (!this.startupRendered) {
        await this.bridge.createStartUpPageContainer(new CreateStartUpPageContainer(payload));
        this.startupRendered = true;
      } else {
        await this.bridge.rebuildPageContainer(new RebuildPageContainer(payload));
      }
      this.lastSignature = frame.signature;
      this.lastEyebrow = topLine;
      this.lastContext = contextLine;
    } catch (err) {
      console.warn("G2 render error:", err);
    }
  }
}
