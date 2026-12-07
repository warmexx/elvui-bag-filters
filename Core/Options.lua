local E, EL, V, P, G = unpack(ElvUI); -- Import: Engine, Locales, PrivateDB, ProfileDB, GlobalDB

local AddOnName, U = ...;
local L = U.L;

local GetItemClassInfo = C_Item.GetItemClassInfo or GetItemClassInfo;
local GetItemSubClassInfo = C_Item.GetItemSubClassInfo or GetItemSubClassInfo;

U.Title = C_AddOns.GetAddOnMetadata(AddOnName, 'Title');
U.numCustomFilters = 5;

P.bagFilter = {};
for i = 1, U.numCustomFilters do
    P.bagFilter['custom' .. i] = { enable = false };
    for j, itemClass in ipairs(U.ItemClass) do
        P.bagFilter['custom' .. i]['itemClass' .. itemClass.id] = { enable = false };
        if itemClass.subClass then
            for k, itemSubClass in ipairs(itemClass.subClass) do
                P.bagFilter['custom' .. i]['itemClass' .. itemClass.id]['subClass' .. itemSubClass.id] = { enable = true };
            end
        end
    end
end

U.SetFilterIcon = function(index, texture)
    E.db.bagFilter['custom'..index].icon = texture;
end

U.GetFilterIcon = function(index)
    return E.db.bagFilter and E.db.bagFilter['custom'..index].icon or 134400;
end

U.SetFilterName = function(index, name)
    E.db.bagFilter['custom' .. index].name = name;
end

U.GetFilterName = function(index)
    return E.db.bagFilter and E.db.bagFilter['custom' .. index].name or L['Custom Filter'] .. ' #' .. index;
end

U.AddCustomFilters = function()
    for i = 1, U.numCustomFilters do
        local filter = E.db.bagFilter['custom' .. i];
        if filter.enable then
            local filterName = U.GetFilterName(i);
            local filterIcon = U.GetFilterIcon(i);

            local SetFilter = function(location, link, type, subType)
                if type and filter['itemClass' .. type] and filter['itemClass' .. type].enable then
                    return not filter['itemClass' .. type]['subClass' .. subType] or filter['itemClass' .. type]['subClass' .. subType].enable;
                end
                return false;
            end

            table.insert(U.Filters, { filterName, filterIcon, SetFilter });
        end
    end
end

U.Options = function()
    E.Options.args.bagFilter = {
        name = U.Title,
        type = 'group',
        childGroups = 'select',
        disabled = function() return not E.private.bags.enable end,
        args = {}
    };

    local group, subGroup;
    for i = 1, U.numCustomFilters do
        group = {
            name = function() return U.GetFilterName(i) end,
            type = 'group',
            order = i,
            childGroups = 'tab',
            get = function(info) return E.db.bagFilter['custom' .. i][info[#info]] end,
            set = function(info, value) E.db.bagFilter['custom' .. i][info[#info]] = value; E.ShowPopup = true end,
            args = {
                description = {
                    name = function() return U.GetFilterName(i) end,
                    image = function() return U.GetFilterIcon(i) end,
                    imageCoords = { 0.1, 0.9, 0.1, 0.9 },
                    type = 'description',
                    order = 1
                },
                spacer1 = {
                    type = 'description',
                    order = 2,
                    name = ' '
                },
                change = {
                    name = L['Change name/icon'],
                    type = 'execute',
                    order = 3,
                    func = function(info)
                        local f = BagFilterPopupFrame;
                        if f:IsShown() then
                            f:Hide();
                        else
                            f.group = i;
                            f:Show();
                        end
                    end
                },
                spacer2 = {
                    type = 'description',
                    order = 4,
                    name = ' '
                },
                enable = {
                    name = EL['Enable'],
                    type = 'toggle',
                    order = 5
                },
                spacer3 = {
                    type = 'description',
                    order = 6,
                    name = ' '
                }
            }
        };

        for j, itemClass in ipairs(U.ItemClass) do
            group.args['itemClass' .. itemClass.id] = {
                name = GetItemClassInfo(itemClass.id),
                type = 'group',
                order = j + 6,
                get = function(info) return E.db.bagFilter['custom' .. i]['itemClass' .. itemClass.id].enable end,
                set = function(info, value) E.db.bagFilter['custom' .. i]['itemClass' .. itemClass.id].enable = value end,
                args = {
                    enable = {
                        name = EL['Enable'],
                        type = 'toggle',
                        order = 1
                    }
                }
            };

            if itemClass.subClass then
                subGroup = group.args['itemClass' .. itemClass.id];
                subGroup.args.spacer = {
                    type = 'description',
                    order = 2,
                    name = ' '
                };

                for k, itemSubClass in ipairs(itemClass.subClass) do
                    subGroup.args['subClass' .. itemSubClass.id] = {
                        name = GetItemSubClassInfo(itemClass.id, itemSubClass.id),
                        type = 'toggle',
                        order = k + 2,
                        get = function(info) return E.db.bagFilter['custom' .. i]['itemClass' .. itemClass.id]['subClass' .. itemSubClass.id].enable end,
                        set = function(info, value) E.db.bagFilter['custom' .. i]['itemClass' .. itemClass.id]['subClass' .. itemSubClass.id].enable = value end
                    };
                end
            end
        end

        E.Options.args.bagFilter.args['custom' .. i] = group;
    end
end

-- Developer tools, for an enUS client. The item class lists are generated by
-- Tools/generate_itemclass.py; these check the result against the running client.
--   /run ElvUI_BagFilter.Check()  lists differences between the client and ItemClass.lua
--   /run ElvUI_BagFilter.Dump()   lists every item class and subclass the client knows
local MAX_ITEM_CLASS_ID = 63;

local function GetName(name)
    if name and name ~= '' then
        return name;
    end
end

local function IsUnused(name)
    name = name:lower();
    return name:find('obsolete', 1, true) or name:find('reserved', 1, true);
end

local function GetUsedSubClasses(classID, excluded)
    local subClasses, count = {}, 0;
    for subClassID = 0, MAX_ITEM_CLASS_ID do
        local name = GetName(GetItemSubClassInfo(classID, subClassID));
        if name and not IsUnused(name) and not excluded[classID .. '/' .. subClassID] then
            subClasses[subClassID] = name;
            count = count + 1;
        end
    end
    return subClasses, count;
end

local function GetListedClasses()
    local listed = {};
    for _, itemClass in ipairs(U.ItemClass) do
        local subClasses = false;
        if itemClass.subClass then
            subClasses = {};
            for _, itemSubClass in ipairs(itemClass.subClass) do
                subClasses[itemSubClass.id] = true;
            end
        end
        listed[itemClass.id] = subClasses;
    end
    return listed;
end

ElvUI_BagFilter = {
    Check = function()
        local listed = GetListedClasses();
        local excluded = U.ItemClassExcluded or {};
        local differences = 0;
        local function Report(...)
            differences = differences + 1;
            print(...);
        end

        for classID = 0, MAX_ITEM_CLASS_ID do
            local name = GetName(GetItemClassInfo(classID));
            local listedSubClasses = listed[classID];
            if not name or IsUnused(name) or excluded[tostring(classID)] then
                if listedSubClasses ~= nil then
                    Report('Listed, unknown to the client:', classID, name);
                end
            else
                local subClasses, count = GetUsedSubClasses(classID, excluded);
                if listedSubClasses == nil then
                    Report('Not listed:', classID, name);
                elseif not listedSubClasses then
                    if count > 1 then
                        Report('Listed without subclasses, the client has ' .. count .. ':', classID, name);
                    end
                else
                    for subClassID = 0, MAX_ITEM_CLASS_ID do
                        if subClasses[subClassID] and not listedSubClasses[subClassID] then
                            Report('Not listed:', classID .. '/' .. subClassID, name .. ': ' .. subClasses[subClassID]);
                        elseif listedSubClasses[subClassID] and not subClasses[subClassID] then
                            Report('Listed, unknown to the client:', classID .. '/' .. subClassID, name);
                        end
                    end
                end
            end
        end

        print(U.Title, differences == 0 and 'item classes match the client.' or (differences .. ' difference(s).'));
    end,
    Dump = function()
        for classID = 0, MAX_ITEM_CLASS_ID do
            local name = GetName(GetItemClassInfo(classID));
            if name then
                print(classID, name);
                for subClassID = 0, MAX_ITEM_CLASS_ID do
                    local subName = GetName(GetItemSubClassInfo(classID, subClassID));
                    if subName then
                        print('   ', classID .. '/' .. subClassID, subName);
                    end
                end
            end
        end
    end
};