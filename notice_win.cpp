// x64: cl /std:c++17 /EHsc /O2 /MT /LD notice_win.cpp /link windowsapp.lib shell32.lib ole32.lib uuid.lib
#define NOMINMAX
#include <windows.h>
#include <shlobj.h>
#include <shellapi.h>
#include <propkey.h>
#include <wrl/client.h>
#include <memory>
#include <winrt/Windows.Foundation.h>
#include <winrt/Windows.Foundation.Collections.h>
#include <winrt/Windows.ApplicationModel.h>
#include <winrt/Windows.UI.Notifications.h>
#include <winrt/Windows.UI.Notifications.Management.h>
#include <string>
#include <chrono>
using namespace winrt;
using namespace winrt::Windows::UI::Notifications;
using namespace winrt::Windows::UI::Notifications::Management;
using Deliver = void (*)(unsigned int, long long, wchar_t const*, wchar_t const*, wchar_t const*, wchar_t const*);

// Called on the receiver thread. Never ask for access from the background or clear Windows history.
extern "C" __declspec(dllexport) int snapshot_v2(long long since, Deliver deliver) noexcept {
    try {
        init_apartment(apartment_type::multi_threaded);
        struct Scope { ~Scope() { uninit_apartment(); } } scope;
        auto reader = UserNotificationListener::Current();
        auto access = reader.GetAccessStatus();
        if (access != UserNotificationListenerAccessStatus::Allowed)
            return access == UserNotificationListenerAccessStatus::Denied ? -2 : -1;
        auto op = reader.GetNotificationsAsync(NotificationKinds::Toast);
        if (op.wait_for(std::chrono::seconds(4)) != winrt::Windows::Foundation::AsyncStatus::Completed) {
            op.Cancel(); return -3;
        }
        auto rows = op.GetResults();
        for (auto const& row : rows) {
            try {
                auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(row.CreationTime().time_since_epoch()).count() - 11644473600000LL;
                if (!deliver || ms < since) continue;
                auto binding = row.Notification().Visual().GetBinding(KnownNotificationBindings::ToastGeneric());
                if (!binding) continue;
                std::wstring app = L"Windows", title, body, identity;
                try { identity = row.AppInfo().AppUserModelId().c_str(); } catch (...) {}
                try { app = row.AppInfo().DisplayInfo().DisplayName().c_str(); } catch (...) {}
                for (auto const& item : binding.GetTextElements()) {
                    auto text = item.Text();
                    if (text.empty()) continue;
                    if (title.empty()) title.assign(text.c_str(), (std::min)(size_t(text.size()),size_t(220)));
                    else if (body.size() < 900) {
                        if (!body.empty()) body += L" ";
                        body.append(text.c_str(),(std::min)(size_t(text.size()),900-body.size()));
                    }
                }
                if (!title.empty()) deliver(row.Id(),ms,app.c_str(),title.c_str(),body.c_str(),identity.c_str());
            } catch (...) { /* One malformed or expired toast must not block the stream. */ }
        }
        return static_cast<int>(rows.Size());
    } catch (...) { return -4; }
}

// Compare opaque IDs to installed items; never parse an incoming string as an executable or a URI.
extern "C" __declspec(dllexport) int open_registered_app(wchar_t const* appId, int launch) noexcept {
    if (!appId || !*appId || wcslen(appId)>512) return 0;
    HRESULT init = CoInitializeEx(nullptr,COINIT_APARTMENTTHREADED);
    if (FAILED(init)) return 0;
    struct Scope { ~Scope() { CoUninitialize(); } } scope;
    try {
        using Microsoft::WRL::ComPtr;
        ComPtr<IShellItem> apps;
        if (FAILED(SHGetKnownFolderItem(FOLDERID_AppsFolder,KF_FLAG_DEFAULT,nullptr,IID_PPV_ARGS(&apps)))) return 0;
        ComPtr<IEnumShellItems> entries;
        if (FAILED(apps->BindToHandler(nullptr,BHID_EnumItems,IID_PPV_ARGS(&entries)))) return 0;
        ComPtr<IShellItem> entry;
        while (entries->Next(1,entry.ReleaseAndGetAddressOf(),nullptr)==S_OK) {
            ComPtr<IShellItem2> detail;
            if (FAILED(entry.As(&detail))) continue;
            PWSTR id=nullptr;
            if (FAILED(detail->GetString(PKEY_AppUserModel_ID,&id)) || !id) continue;
            std::unique_ptr<wchar_t,decltype(&CoTaskMemFree)> text(id,CoTaskMemFree);
            if (CompareStringOrdinal(id,-1,appId,-1,TRUE)!=CSTR_EQUAL) continue;
            if (!launch) return 1;
            PIDLIST_ABSOLUTE pidl=nullptr;
            if (FAILED(SHGetIDListFromObject(entry.Get(),&pidl)) || !pidl) return 0;
            struct ReleasePidl { PIDLIST_ABSOLUTE p; ~ReleasePidl() { ILFree(p); } } item{pidl};
            SHELLEXECUTEINFOW info{};info.cbSize=sizeof(info);
            info.fMask=SEE_MASK_IDLIST|SEE_MASK_FLAG_NO_UI|SEE_MASK_NOASYNC;
            info.lpIDList=pidl;info.nShow=SW_SHOWNORMAL;
            return ShellExecuteExW(&info) ? 1 : 0;
        }
    } catch (...) {return 0;}
    return 0;
}
