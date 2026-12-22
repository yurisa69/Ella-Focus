"use strict";

const NATIVE_APP = "ellaPageColor";

browser.runtime.onMessage.addListener((message, sender) => {
  if (!message || message.type !== "ella-page-color" || !sender.tab) {
    return undefined;
  }

  return browser.runtime.sendNativeMessage(NATIVE_APP, {
    url: message.url || sender.url || "",
    color: message.color || "",
    tabId: sender.tab.id
  });
});

browser.tabs.onActivated.addListener(({ tabId }) => {
  browser.tabs.sendMessage(tabId, { type: "ella-refresh-page-color" }).catch(() => {});
});

browser.webNavigation.onHistoryStateUpdated.addListener(details => {
  if (details.frameId === 0) {
    browser.tabs.sendMessage(details.tabId, { type: "ella-refresh-page-color" }).catch(() => {});
  }
});

browser.webNavigation.onReferenceFragmentUpdated.addListener(details => {
  if (details.frameId === 0) {
    browser.tabs.sendMessage(details.tabId, { type: "ella-refresh-page-color" }).catch(() => {});
  }
});
