-- ----------------------------------------------------------------------------
--
-- Workfile: chat.lua
-- Copyright � 2006, Targem LLC. All rights reserved.
--
-- ----------------------------------------------------------------------------
--  $Id:  $
-- ----------------------------------------------------------------------------

if UI.Chat then
	return
else
	UI.Chat = {}
end


-- ------------------------------
-- interface functions
-- ------------------------------

--
function UI.Chat:AddMessage( uid, nickName, channel, text, isGm )

	if type( uid ) ~= "userdata" then
		sys.log( "UI.Chat:AddMessage()[ERROR]: invalid type of the 1-st parameter (\"uid\"); \"userdata\" (u64) expected, got \"%s\"", type( uid ) )
		uid = UI.INVALID_U64_ID
	end

	if type( nickName ) ~= "string" then
		sys.log( "UI.Chat:AddMessage()[ERROR]: invalid type of the 2-nd parameter (\"nickName\"); \"string\" expected, got \"%s\"", type( nickName ) )
		nickName = "Unknown"
	end

	if type( channel ) ~= "string" then
		sys.log( "UI.Chat:AddMessage()[ERROR]: invalid type of the 3-rd parameter (\"channel\"); \"string\" expected, got \"%s\"", type( channel ) )
		channel = "Unknown"
	end

	if type( text ) ~= "string" then
		sys.log( "UI.Chat:AddMessage()[ERROR]: invalid type of the 4-th parameter (\"text\"); \"string\" expected, got \"%s\"", type( text ) )
		text = "no text"
	end
	
	if type( isGm ) ~= "boolean" then
		sys.log( "UI.Chat:AddMessage()[ERROR]: invalid type of the 5-th parameter (\"isGm\"); \"boolean\" expected, got \"%s\"", type( isGm ) )
		isGm = false
	end

	local msg = self:CreateEmptyMsg()

	msg.type			= self.msgTypes.CHANNEL
	msg.uid				= uid
	msg.nickName		= nickName
	msg.channel			= channel
	msg.text			= text	
	msg.params.isGm		= isGm

	local channelType = UI.Chat:GetChannelTypeByMsg( msg )

	if _G.GetCurrentGameMode() ~= 0 and channelType == UI.Chat.ChannelTypes.BATTLE then

		local playerInfo = _G.GetPlayerInfoByUid( uid )
		if not playerInfo then
			sys.log( "UI.Chat:AddMessage()[ERROR]: cannot find player info for uid %s", _G.U64ToStr( uid ) )
		end

		local localPlayerInfo = _G.GetPlayerInfo( _G.Game_LocalClientNum() )

		if ( playerInfo and localPlayerInfo and playerInfo.team == localPlayerInfo.team ) or _G.GetCurrentGameMode() == ai.Gameplay.FREE_SPACE then
			msg.color = self.colorIds.PARTY
		else
			msg.color = self.colorIds.ENEMY
		end

	elseif channelType == UI.Chat.ChannelTypes.SQUAD or channelType == UI.Chat.ChannelTypes.LOBBY then
	
		msg.color = self.colorIds.RAID
	

	elseif channelType == UI.Chat.ChannelTypes.CLAN then

		msg.color = self.colorIds.GUILD

	else

		msg.color = self.colorIds.SAY
	
	end

	self:AddMsgInternal( msg )

end

--
function UI.Chat:AddClanMotD( text )
	if type( text ) ~= "string" then
		sys.log( "UI.Chat:AddClanMotD()[ERROR]: invalid type of the 1-th parameter (\"text\"); \"string\" expected, got \"%s\"", type( text ) )
		text = "no text"
	end
	local msg = self:CreateEmptyMsg()
	msg.type		= self.msgTypes.MOTD
	msg.uid			= UI.INVALID_U64_ID
	msg.nickName	= ""
	msg.channel		= self.clanChannel
	msg.text		= text	
	msg.params.isGm	= false
	msg.color		= self:GetMsgTypeColor( msg.type )
	self:AddMsgInternal( msg )
end

--
function UI.Chat:AddPrivateMessage( uid, nickName, text, to, isGm )

	if type( uid ) ~= "userdata" then
		sys.log( "UI.Chat:AddPrivateMessage()[ERROR]: invalid type of the 1-st parameter (\"uid\"); \"userdata\" (u64) expected, got \"%s\"", type( uid ) )
		uid = UI.INVALID_U64_ID
	end

	if type( nickName ) ~= "string" then
		sys.log( "UI.Chat:AddPrivateMessage()[ERROR]: invalid type of the 2-nd parameter (\"nickName\"); \"string\" expected, got \"%s\"", type( nickName ) )
		nickName = "Unknown"
	end

	if type( text ) ~= "string" then
		sys.log( "UI.Chat:AddPrivateMessage()[ERROR]: invalid type of the 3-rd parameter (\"text\"); \"string\" expected, got \"%s\"", type( text ) )
		text = "no text"
	end

	local msg = self:CreateEmptyMsg()

	if to then
		msg.type	= self.msgTypes.PRIVATE_TO
	else
		msg.type	= self.msgTypes.PRIVATE_FROM
	end
	msg.color		= self:GetMsgTypeColor( msg.type )
	msg.uid			= uid
	msg.nickName	= nickName
	msg.text		= text	
	msg.params.isGm	= isGm

	self:AddMsgInternal( msg )

	UI:PlayGlobalSound( "sound/ui/incomingPrivateMessage" )

end


--
function UI.Chat:AddQuestMessage( nickName, text )

	if type( nickName ) ~= "string" then
		sys.log( "UI.Chat:AddQuestMessage()[ERROR]: invalid type of the 1-st parameter (\"nickName\"); \"string\" expected, got \"%s\"", type( nickName ) )
		nickName = "no nickname"
	end

	if type( text ) ~= "string" then
		sys.log( "UI.Chat:AddQuestMessage()[ERROR]: invalid type of the 2-nd parameter (\"text\"); \"string\" expected, got \"%s\"", type( text ) )
		text = "no text"
	end

	local msg = self:CreateEmptyMsg()

	msg.type		= self.msgTypes.QUEST
	msg.color		= self:GetMsgTypeColor( msg.type )
	msg.nickName	= nickName
	msg.text		= text

	self:AddMsgInternal( msg )

end


--
function UI.Chat:AddGameplayMessage( uid, nickName, text )

	if type( nickName ) ~= "string" then
		sys.log( "UI.Chat:AddPrivateMessage()[ERROR]: invalid type of the 2-nd parameter (\"nickName\"); \"string\" expected, got \"%s\"", type( nickName ) )
		nickName = "Unknown"
	end

	if type( text ) ~= "string" then
		sys.log( "UI.Chat:AddGameplayMessage()[ERROR]: invalid type of the 1-st parameter (\"text\"); \"string\" expected, got \"%s\"", type( text ) )
		text = "no text"
	end

	local msg = self:CreateEmptyMsg()

	msg.type		= self.msgTypes.GAMEPLAY
	msg.color		= self:GetMsgTypeColor( msg.type )
	msg.nickName	= nickName
	msg.uid			= uid
	msg.text		= text

	self:AddMsgInternal( msg )

end


--
function UI.Chat:AddSystemMessageWithNicknames( uid, nickName, text, defs )

	if type( text ) ~= "string" then
		sys.log( "UI.Chat:AddSystemMessageWithNicknames()[ERROR]: invalid type of the 1-st parameter (\"text\"); \"string\" expected, got \"%s\"", type( text ) )
		text = "no text"
	end

	local msg = self:CreateEmptyMsg()

	msg.type	= self.msgTypes.SYSTEM_WITH_NICKNAMES
	msg.color	= self:GetMsgTypeColor( msg.type )
	msg.nickName = nickName
	msg.uid 	= uid
	msg.text	= text	
	msg.defs 	= defs

	self:AddMsgInternal( msg )
	
end 


--
function UI.Chat:AddScreenshotMessage( fileName )

	local msg = self:CreateEmptyMsg()

	msg.type	= self.msgTypes.SCREENSHOT
	msg.color	= self:GetMsgTypeColor( msg.type )
	msg.data 	= fileName

	self:AddMsgInternal( msg )
	
end 


--
function UI.Chat:AddLobbyInviteMessage( uid, nickName, text, lid )

	local msg = self:CreateEmptyMsg()

	msg.type	= self.msgTypes.LOBBY_INVITE
	msg.color	= self:GetMsgTypeColor( msg.type )
	msg.nickName = nickName
	msg.uid 	= uid
	msg.data 	= lid
	msg.text 	= text

	self:AddMsgInternal( msg )
	
end 


--
function UI.Chat:AddSystemMessage( text, colorId )

	if type( text ) ~= "string" then
		sys.log( "UI.Chat:AddSystemMessage()[ERROR]: invalid type of the 1-st parameter (\"text\"); \"string\" expected, got \"%s\"", type( text ) )
		text = "no text"
	end

	if colorId ~= nil then
		if type( colorId ) == "number" then
			if UI:Val2Key( self.colorIds, colorId ) == "" then
				sys.log( "UI.Chat:AddSystemMessage()[ERROR]: invalid colorId %d", colorId )
				colorId = nil
			end
		else
			sys.log( "UI.Chat:AddSystemMessage()[ERROR]: invalid type of the 2-nd parameter (\"colorId\"); \"colorId\" or \"nil\" expected, got \"%s\"", type( colorId ) )
			colorId = nil
		end
	end

	local msg = self:CreateEmptyMsg()

	msg.type	= self.msgTypes.SYSTEM
	msg.color	= colorId or self:GetMsgTypeColor( msg.type )
	msg.text	= text	

	self:AddMsgInternal( msg )
	
end


--
function UI.Chat:AddSystemMessageForChannel( text, channel, colorId )

	if type( text ) ~= "string" then
		sys.log( "UI.Chat:AddSystemMessageForChannel()[ERROR]: invalid type of the 1-st parameter (\"text\"); \"string\" expected, got \"%s\"", type( text ) )
		text = "no text"
	end

	if type( channel ) ~= "string" then
		sys.log( "UI.Chat:AddSystemMessageForChannel()[ERROR]: invalid type of the 2-nd parameter (\"channel\"); \"string\" expected, got \"%s\"", type( channel ) )
		channel = ""
	end

	if colorId ~= nil then
		if type( colorId ) == "number" then
			if UI:Val2Key( self.colorIds, colorId ) == "" then
				sys.log( "UI.Chat:AddSystemMessageForChannel()[ERROR]: invalid colorId %d", colorId )
				colorId = nil
			end
		else
			sys.log( "UI.Chat:AddSystemMessageForChannel()[ERROR]: invalid type of the 3-rd parameter (\"colorId\"); \"colorId\" or \"nil\" expected, got \"%s\"", type( colorId ) )
			colorId = nil
		end
	end

	local msg = self:CreateEmptyMsg()

	msg.type	= self.msgTypes.CHANNEL
	msg.color	= colorId or self:GetMsgTypeColor( self.msgTypes.SYSTEM )
	msg.channel	= channel
	msg.text	= text

	self:AddMsgInternal( msg )

end


--
function UI.Chat:AddBattleLogMsg( id, params )
	if type( id ) ~= "string" then
		sys.log( "UI.Chat:AddBattleLogMsg()[ERROR]: invalid type of the 1-st parameter (\"text\"); \"string\" expected, got \"%s\"", type( text ) )
		return
	end

	local msg = self:CreateEmptyMsg()
	msg.type	= self.msgTypes.BATTLE_LOG_WIDE
	msg.color	= self:GetMsgTypeColor( msg.type )
	msg.channel= "battleLog"
	
	if id == "kill" then
		if type( params ) ~= "table" then
			sys.log( "UI.Chat:AddBattleLogMsg()[ERROR]: for first param id == \"kill\" invalid type of the 2-st parameter (\"params\"); \"table\" expected, got \"%s\"", type( params ) )
			return
		end
		if not params.killer or type( params.killer ) ~= "table" or not params.victim or type( params.victim ) ~= "table" or not params.itemDefName or type( params.itemDefName ) ~= "string" then
			sys.log( "UI.Chat:AddBattleLogMsg()[ERROR]: invalid param table. See description in UI:GameChat_AddBattleLogMessage( id, params ) in uipublic.lua" )
			return
		end
		if params.killer.isDef == nil or type( params.killer.isDef ) ~= "boolean" or 
			not params.killer.name or type( params.killer.name ) ~= "string" or 
			not params.killer.uid or type( params.killer.uid ) ~= "userdata" or
			not params.killer.isShip == nil or type( params.killer.isShip ) ~= "boolean" 
		then
			sys.log( "UI.Chat:AddBattleLogMsg()[ERROR]: invalid param.killer table. See description in UI:GameChat_AddBattleLogMessage( id, params ) in uipublic.lua" )
			return
		end
		if params.victim.isDef == nil or type( params.victim.isDef ) ~= "boolean" or 
			not params.victim.name or type( params.victim.name ) ~= "string" or 
			not params.victim.uid or type( params.victim.uid ) ~= "userdata" 
		then
			sys.log( "UI.Chat:AddBattleLogMsg()[ERROR]: invalid param.victim table. See description in UI:GameChat_AddBattleLogMessage( id, params ) in uipublic.lua" )
			return
		end
		if params.numAssists then 
			if not type( params.numAssists ) == "number" or not params.damagePercent or not type( params.damagePercent ) == "number" then
				sys.log( "UI.Chat:AddBattleLogMsg()[ERROR]: invalid param table. See description in UI:GameChat_AddBattleLogMessage( id, params ) in uipublic.lua" )
				return
			end
			
		end
		msg.additionType = "kill"
		msg.killer = params.killer
		msg.victim = params.victim
		msg.itemDefName = params.itemDefName
		if params.numAssists then
			msg.numAssists = params.numAssists
			msg.damagePercent = params.damagePercent
		end

		-- hack: battle log visiblem, when battle is ended. This mean that entity may be not valid. Save localized name right now
		if msg.itemDefName == "(crash)" and not msg.killer.isShip then
			msg.killer.localizedName = ""
		else
			if msg.killer.playerId == -1 then
				--params.killer.name
				if params.killer.isShip then
					msg.killer.localizedName = UI:GetBotNameByDef( params.killer.name )
				else
					msg.killer.localizedName = UI:GetEntityLocalizedNameByDef( params.killer.name, false, false, false )
				end
			end
		end

		if params.victim.isShip then
			if msg.victim.playerId == -1 then
				msg.victim.localizedName = UI:GetBotNameByDef( params.victim.name )
			end
		else
			msg.victim.localizedName = UI:GetEntityLocalizedNameByDef( params.victim.name, false, false, false )
		end

		-- disable kill messages in battle channel
		--[[if cvars.cl_combatLogInChat > 0 then
			local msgT = {}
			UI:CopyTable( msg, msgT )
			msgT.type	= self.msgTypes.BATTLE_LOG
			msgT.color	= self.colorIds.BATTLE_LOG
			msgT.channel= "#battle_111"
			self:AddMsgInternal( msgT )
		end]]
		
	elseif id == "kill_assist" then
		if type( params ) ~= "table" then
			sys.log( "UI.Chat:AddBattleLogMsg()[ERROR]: for first param id == \"kill\" invalid type of the 2-st parameter (\"params\"); \"table\" expected, got \"%s\"", type( params ) )
			return
		end
		if not params.assistant or type( params.assistant ) ~= "table" then
			sys.log( "UI.Chat:AddBattleLogMsg()[ERROR]: invalid param table. See description in UI:GameChat_AddBattleLogMessage( id, params ) in uipublic.lua" )
			return
		end
		if params.assistant.isDef == nil or type( params.assistant.isDef ) ~= "boolean" or 
			not params.assistant.name or type( params.assistant.name ) ~= "string" or 
			not params.assistant.uid or type( params.assistant.uid ) ~= "userdata" 
		then
			sys.log( "UI.Chat:AddBattleLogMsg()[ERROR]: invalid param.killer table. See description in UI:GameChat_AddBattleLogMessage( id, params ) in uipublic.lua" )
			return
		end
		if params.damage ~= nil and type( params.damage ) ~= "number" then
			sys.log( "UI.Chat:AddBattleLogMsg()[ERROR]: invalid param table. See description in UI:GameChat_AddBattleLogMessage( id, params ) in uipublic.lua" )
			return
		end
		if params.buffs ~= nil and type( params.buffs ) ~= "table" then
			sys.log( "UI.Chat:AddBattleLogMsg()[ERROR]: invalid param table. See description in UI:GameChat_AddBattleLogMessage( id, params ) in uipublic.lua" )
			return
		end
		if params.debuffs ~= nil and type( params.debuffs ) ~= "table" then
			sys.log( "UI.Chat:AddBattleLogMsg()[ERROR]: invalid param table. See description in UI:GameChat_AddBattleLogMessage( id, params ) in uipublic.lua" )
			return
		end
		
		msg.additionType = "kill_assistant"
		msg.assistant = params.assistant
		msg.damage = params.damage
		msg.buffs = params.buffs
		msg.debuffs = params.debuffs

	elseif id == "clanship_damage" then

		msg = nil

	else
		sys.log( "UI.Chat:AddBattleLogMsg()[ERROR]: unknown id %s. See awailable id in UI:GameChat_AddBattleLogMessage( id, params ) in uipublic.lua", id )
		return
	end

	if msg then
		self:AddMsgInternal( msg )
	end

end


--
function UI.Chat:AddSquadFinderGroupCreateMessage( params )

	local msg = self:CreateEmptyMsg()

	msg.type	= self.msgTypes.SQUAD_FINDER
	msg.color	= self:GetMsgTypeColor( msg.type )
	msg.data	= params

	self:AddMsgInternal( msg )

end


--
function UI.Chat:ClearMessages()

	--self:InitDefaultTab()

	for i = 1, #self.Tabs do
		self:ClearTab( i )
	end

	UI:SendUiEvent( UI.EV_CHAT_CLEAR, UI.INVALID_UI_HANDLE, UI.INVALID_UI_HANDLE, UI.DELIVER_IMMEDIATE, 0, 0, 0, 0 )

end


--
function UI.Chat:ClearTab( tabIdx )

	local tab 
	if tabIdx ~= nil then
		if not self.Tabs[ tabIdx ] then
			sys.log( "UI.Chat:ClearTab()[ERROR]: param tabIdx(%d) out of range", tabIdx )
			return
		end
		tab = self.Tabs[ tabIdx ]
	else
		if not self.Tabs[ self.currentTabId ] then
			sys.log( "UI.Chat:ClearTab()[ERROR]: self.currentTabId(%d) out of range", tabIdx )
			return
		end
		tab = self.Tabs[ self.currentTabId ]
	end

	-- subscribe to tab's channels and init it
	tab.msgs		= {}
	tab.firstMsgId	= UI.Chat.firstMsgId
	tab.numMsgs		= UI.Chat.numMsgs
	tab.history		= {}
	tab.historyIdx	= UI.Chat.historyIdx
	tab.data.tabIdx	= tabIdx
	tab.bHidden		= false

	if tabIdx~= nil then
		if tabIdx == self.currentTabId then
			UI:SendUiEvent( UI.EV_CHAT_CLEAR, UI.INVALID_UI_HANDLE, UI.INVALID_UI_HANDLE, UI.DELIVER_IMMEDIATE, 0, 0, 0, 0 )
		end
	else
		UI:SendUiEvent( UI.EV_CHAT_CLEAR, UI.INVALID_UI_HANDLE, UI.INVALID_UI_HANDLE, UI.DELIVER_IMMEDIATE, 0, 0, 0, 0 )
	end

end


--
function UI.Chat:OnUserJoin( uid, nickName, channel )

	if type( uid ) ~= "userdata" then
		sys.log( "UI.Chat:OnUserJoin()[ERROR]: invalid type of the 1-st parameter (\"uid\"); \"userdata\" (u64) expected, got \"%s\"", type( uid ) )
		uid = UI.INVALID_U64_ID
	end

	if type( nickName ) ~= "string" then
		sys.log( "UI.Chat:OnUserJoin()[ERROR]: invalid type of the 2-nd parameter (\"nickName\"); \"string\" expected, got \"%s\"", type( nickName ) )
		nickName = "Unknown"
	end

	if type( channel ) ~= "string" then
		sys.log( "UI.Chat:OnUserJoin()[ERROR]: invalid type of the 3-rd parameter (\"channel\"); \"string\" expected, got \"%s\"", type( channel ) )
		channel = "Unknown"
	end

	local msg = self:CreateEmptyMsg()

	msg.type		= self.msgTypes.JOIN
	msg.color		= self:GetMsgTypeColor( msg.type )
	msg.uid			= uid
	msg.nickName	= nickName
	msg.channel		= channel

	self:AddMsgInternal( msg )

end


--
function UI.Chat:OnUserLeave( uid, nickName, channel )

	if type( uid ) ~= "userdata" then
		sys.log( "UI.Chat:OnUserLeave()[ERROR]: invalid type of the 1-st parameter (\"uid\"); \"userdata\" (u64) expected, got \"%s\"", type( uid ) )
		uid = UI.INVALID_U64_ID
	end

	if type( nickName ) ~= "string" then
		sys.log( "UI.Chat:OnUserLeave()[ERROR]: invalid type of the 2-nd parameter (\"nickName\"); \"string\" expected, got \"%s\"", type( nickName ) )
		nickName = "Unknown"
	end

	if type( channel ) ~= "string" then
		sys.log( "UI.Chat:OnUserLeave()[ERROR]: invalid type of the 3-rd parameter (\"channel\"); \"string\" expected, got \"%s\"", type( channel ) )
		channel = "Unknown"
	end

	-- � �������� ���� ��������� ������� ���� ������ �� ��������; �� ����, ���??
	if true then
		return
	end

	local msg = self:CreateEmptyMsg()

	msg.type		= self.msgTypes.LEAVE
	msg.color		= self:GetMsgTypeColor( msg.type )
	msg.uid			= uid
	msg.nickName	= nickName
	msg.channel		= channel

	self:AddMsgInternal( msg )

end


--
function UI.Chat:OnMuted( time )

	if type( time ) ~= "number" then
		sys.log( "UI.Chat:OnMuted()[ERROR]: invalid type of the 1-st parameter (\"time\"); \"number\" expected, got \"%s\"", type( time ) )
		time = 0
	end

	local msg = self:CreateEmptyMsg()

	msg.type				= self.msgTypes.IGNORED
	msg.color				= self:GetMsgTypeColor( msg.type )
	msg.params.ignoreTime	= time

	self:AddMsgInternal( msg )

end


--
function UI.Chat:OnNickList( uid, nickName, channel )

	if type( uid ) ~= "userdata" then
		sys.log( "UI.Chat:OnNickList()[ERROR]: invalid type of the 1-st parameter (\"uid\"); \"userdata\" (u64) expected, got \"%s\"", type( uid ) )
		uid = UI.INVALID_U64_ID
	end

	if type( nickName ) ~= "string" then
		sys.log( "UI.Chat:OnNickList()[ERROR]: invalid type of the 2-nd parameter (\"nickName\"); \"string\" expected, got \"%s\"", type( nickName ) )
		nickName = "Unknown"
	end

	if type( channel ) ~= "string" then
		sys.log( "UI.Chat:OnNickList()[ERROR]: invalid type of the 3-rd parameter (\"channel\"); \"string\" expected, got \"%s\"", type( channel ) )
		channel = "Unknown"
	end

	local msg = self:CreateEmptyMsg()

	msg.type		= self.msgTypes.LIST
	msg.color		= self:GetMsgTypeColor( msg.type )
	msg.uid			= uid
	msg.nickName	= nickName
	msg.channel		= channel

	self:AddMsgInternal( msg )

end


--
function UI.Chat:OnFinishNickList( channel, usersCount )

	if type( channel ) ~= "string" then
		sys.log( "UI.Chat:OnFinishNickList()[ERROR]: invalid type of the 1-st parameter (\"channel\"); \"string\" expected, got \"%s\"", type( channel ) )
		channel = "Unknown"
	end

	if type( usersCount ) ~= "number" then
		sys.log( "UI.Chat:OnFinishNickList()[ERROR]: invalid type of the 2-nd parameter (\"usersCount\"); \"number\" expected, got \"%s\"", type( usersCount ) )
		number = 0
	end

	local msg = self:CreateEmptyMsg()

	msg.type				= self.msgTypes.LIST_TOTAL
	msg.color				= self:GetMsgTypeColor( msg.type )
	msg.params.usersCount	= usersCount

	self:AddMsgInternal( msg )

end


--
function UI.Chat:GetNumMsgs( tabId )

	if tabId == nil then
		tabId = self.currentTabId
	end

	if not self.Tabs[ tabId ] then
		--sys.log( "UI.Chat:GetNumMsgs()[ERROR]: self.currentTabId(%d) out of range", self.currentTabId )
		return 0
	end

	local tab = self.Tabs[ tabId ]

	return tab.numMsgs

end


--
function UI.Chat:GetFirstMsgId( tabId )

	if tabId == nil then
		tabId = self.currentTabId
	end

	if not self.Tabs[ tabId ] then
		--sys.log( "UI.Chat:GetFirstMsgId()[ERROR]: self.currentTabId(%d) out of range", self.currentTabId )
		return -1
	end

	local tab = self.Tabs[ tabId ]
	return tab.firstMsgId

end


--
function UI.Chat:GetLastMsgId( tabId )

	if tabId == nil then
		tabId = self.currentTabId
	end

	if not self.Tabs[ tabId ] then
		--sys.log( "UI.Chat:GetLastMsgId()[ERROR]: self.currentTabId(%d) out of range", self.currentTabId )
		return -1
	end

	local tab = self.Tabs[ tabId ]

	if tab.numMsgs == 0 then
		return -1
	end

	return tab.firstMsgId + tab.numMsgs - 1

end


--
function UI.Chat:GetMsg( id, tab )

	if not tab then 
		tab = self.currentTabId
	end

	if not self.Tabs[ tab ] then
		sys.log( "UI.Chat:GetMsg()[ERROR]: tab(%d) out of range", tab )
		return nil
	end

	local tab = self.Tabs[ tab ]

	return tab.msgs[ id ]

end


--
function UI.Chat:HandleInput( text )

	if type( text ) ~= "string" then
		sys.log( "UI.Chat:HandleInput()[ERROR]: invalid type of the 1-st parameter (\"text\"); \"string\" expected, got \"%s\"", type( text ) )
		return
	end

	--[[if not self:IsInInputMode() then
		sys.log( "UI.Chat:HandleInput()[ERROR]: chat is not in input mode" )
		return
	end]]

	if UI:IsStrEmpty( text ) then
		return
	end


	local command = string.match( text, "^/([^%s]+)" )
	local bWisper = command == "w" or command == "whisper"

	if self:GetTabType( self.currentTabId ) == "WHISPER" then
		if not bWisper then
			self:AddSystemMessage( UI:GetStringByName( "chat_notWhisper" ) )
			return
		end
	--[[else
		-- SC-116173. � ����� � ��������� ��������� � ����, ��������� ��������� ���
		if not command and ( cvars.cl_versionType == "live" or cvars.cl_versionType == "pubtest" )then
			self:AddSystemMessage( UI:GetStringByName( "chat_notAvailable" ) )
			return
		end]]

	--[[else
		-- SC-116305
		if not command and not self:CanInput() then
			return
		end]]
	end

	local bAllowTradingLinks = true

	if not bWisper then
		local curTab = self.Tabs[ self.currentTabId ]
		if curTab and ( curTab.type == "GLOBAL" or curTab.type == "BATTLE_LOG" ) then
			bAllowTradingLinks = false
		end
	end

	local textToSend = text

	if not bAllowTradingLinks then
		textToSend = UI.EffectEditLinksWnd:Transfer2Plain( text )
	end

	_G.GameChat_HandleInput( textToSend )

	self:AddHistory( text )

end


-- SC-116305. ��������� ������� ����������� ����� � ��� �� ������ ��������
function UI.Chat:CanInput()

	local minBattles			= UI:GetTradingSellerMinBattles()
	local playerBattles 		= _G.MasterServer_GetAntibotCounter()

	local bInputEnable = ( minBattles == -1 ) or ( minBattles <= playerBattles )

	if not bInputEnable then

		local text = UI:GetStringByName( "chat_invalidNumBattles" )
		local strNumBattles = string.format( "%d/%d", playerBattles, minBattles )

		local numSubst = 0
		text, numSubst = string.gsub( text, "%$num_battles%$", strNumBattles )
		if numSubst == 0 then
			sys.log( "UI.Chat:CanInput()[ERROR]: cannot find placeholder '$num_battles$' in string 'chat_invalidNumBattles'" )
			text = string.format( "[INVALID STRING]Num battles required: %s", strNumBattles )
		end

		self:AddSystemMessage( text )

	end

	return bInputEnable

end


--
function UI.Chat:Show()

	if self:IsVisible() then
		return
	end

	if UI.ChatWnd and UI.ChatWnd.w then
		UI.ChatWnd:Show()
	else
		sys.log( "UI.Chat:Show()[ERROR]: cannot find table \"UI.ChatWnd\"" )
	end

end


--
function UI.Chat:Hide()

	if not self:IsVisible() then
		return
	end

	self:StopInput()

	UI.ChatWnd:Hide()

end


--
function UI.Chat:IsVisible()

	return UI.ChatWnd and UI.ChatWnd.w and UI.ChatWnd:IsOnScreen()

end


--
function UI.Chat:StartInput( bSound )

	if self:IsInInputMode() then
		return
	end

	if not self:IsVisible() then
		sys.log( "UI.Chat:StartInput()[ERROR]: chat is not visible" )
		return
	end

	if UI.ChatWnd and UI.ChatWnd.w then
		UI.ChatWnd:StartInput( bSound )
	end

end


--
function UI.Chat:StopInput()

	if not self:IsInInputMode() then
		return
	end

	if UI.ChatWnd and UI.ChatWnd.w then
		UI.ChatWnd:StopInput()
	end

end


--
function UI.Chat:IsInInputMode()

	if not UI.ChatWnd or not UI.ChatWnd.w then
		return false
	end

	return UI.ChatWnd:IsInInputMode()

end

--
function UI.Chat:GetMsgChannel( msgId, tab )
	if type( msgId ) ~= "number" then
		sys.log( "UI.Chat:GetMsgNickname()[ERROR]: invalid type of the 1-st parameter (\"msgId\"); \"number\" expected, got \"%s\"", type( msgId ) )
		return ""
	end
	local msg = self:GetMsg( msgId, tab )
	if not msg then
		sys.log( "UI.Chat:GetMsgType()[ERROR]: cannot find msg with id %s", tostring( msgId ) )
		return 0
	end
	if msg.channel then return msg.channel end
	return ""
end

--
function UI.Chat:GetMsgType( msgId, tab )

	if type( msgId ) ~= "number" then
		sys.log( "UI.Chat:GetMsgNickname()[ERROR]: invalid type of the 1-st parameter (\"msgId\"); \"number\" expected, got \"%s\"", type( msgId ) )
		return ""
	end
	local msg = self:GetMsg( msgId, tab )
	if not msg then
		sys.log( "UI.Chat:GetMsgType()[ERROR]: cannot find msg with id %s", tostring( msgId ) )
		return 0
	end
	return msg.type
end

--
function UI.Chat:GetMsgSenderUid( msgId, tab )
	if type( msgId ) ~= "number" then
		sys.log( "UI.Chat:GetMsgSenderUid()[ERROR]: invalid type of the 1-st parameter (\"msgId\"); \"number\" expected, got \"%s\"", type( msgId ) )
		return ""
	end
	local msg = self:GetMsg( msgId, tab )
	if not msg then
		sys.log( "UI.Chat:GetMsgSenderUid()[ERROR]: cannot find msg with id %s", tostring( msgId ) )
		return u64( 0, 0 )
	end
	if msg.type == UI.Chat.msgTypes.QUEST then
		return u64( 0, 0 )
	elseif msg.uid then
		return msg.uid
	else
		sys.log( "UI.Chat:GetMsgSenderUid()[ERROR]: msg.uid is nil for type '%s'", UI:Val2Key( UI.Chat.msgTypes, msg.type ) )
		return u64( 0, 0 )
	end
end

--
function UI.Chat:GetMsgColors( msgId, tab )
	if type( msgId ) ~= "number" then
		sys.log( "UI.Chat:GetMsgColors()[ERROR]: invalid type of the 1-st parameter (\"msgId\"); \"number\" expected, got \"%s\"", type( msgId ) )
		return ""
	end
	local msg = self:GetMsg( msgId, tab )
	if not msg then
		sys.log( "UI.Chat:GetMsgColors()[ERROR]: cannot find msg with id %s", tostring( msgId ) )
		return nil
	end
	if msg.colors == nil then
		sys.log( "UI.Chat:GetMsgColors()[ERROR]: cannot find colors for msgType '%s'", UI:Val2Key( UI.Chat.msgTypes, msg.type ) )
		return {}
	end
	return msg.colors
end

--
function UI.Chat:GetMsgDefs( msgId, tab )
	if type( msgId ) ~= "number" then
		sys.log( "UI.Chat:GetMsgDefs()[ERROR]: invalid type of the 1-st parameter (\"msgId\"); \"number\" expected, got \"%s\"", type( msgId ) )
		return ""
	end
	local msg = self:GetMsg( msgId, tab )
	if not msg then
		sys.log( "UI.Chat:GetMsgDefs()[ERROR]: cannot find msg with id %s", tostring( msgId ) )
		return nil
	end
	if msg.defs == nil then
		sys.log( "UI.Chat:GetMsgDefs()[ERROR]: cannot find defs for msgType '%s'", UI:Val2Key( UI.Chat.msgTypes, msg.type ) )
		return {}
	end
	return msg.defs
end

--
function UI.Chat:GetMsgAdditionalData( msgId, tab )
	if type( msgId ) ~= "number" then
		sys.log( "UI.Chat:GetMsgAdditionalData()[ERROR]: invalid type of the 1-st parameter (\"msgId\"); \"number\" expected, got \"%s\"", type( msgId ) )
		return ""
	end
	local msg = self:GetMsg( msgId, tab )
	if not msg then
		sys.log( "UI.Chat:GetMsgAdditionalData()[ERROR]: cannot find msg with id %s", tostring( msgId ) )
		return nil
	end
	return msg.data
end

--
function UI.Chat:GetMsgNickname( msgId, tab )
	if type( msgId ) ~= "number" then
		sys.log( "UI.Chat:GetMsgNickname()[ERROR]: invalid type of the 1-st parameter (\"msgId\"); \"number\" expected, got \"%s\"", type( msgId ) )
		return ""
	end
	local msg = self:GetMsg( msgId, tab )
	if not msg then
		sys.log( "UI.Chat:GetMsgNickname()[ERROR]: cannot find msg with id %s", tostring( msgId ) )
		return ""
	end
	if msg.type == UI.Chat.msgTypes.SYSTEM_WITH_NICKNAMES or msg.type == UI.Chat.msgTypes.KILL_MESSAGE then
		if type( msg.nickName ) == "table" then
			for k, v in pairs( msg.nickName ) do 
				v = UI:ShieldSpecSymbolsForMetatext( v )
			end
			return msg.nickName
		else
			return UI:ShieldSpecSymbolsForMetatext( msg.nickName )
		end
	elseif msg.type == UI.Chat.msgTypes.QUEST then
		return msg.nickName
	elseif msg.nickName then
		return UI:ShieldSpecSymbolsForMetatext( msg.nickName )
	else
		sys.log( "UI.Chat:GetMsgNickname()[ERROR]: cannot find nickanmes for msgType '%s'", UI:Val2Key( UI.Chat.msgTypes, msg.type ) )
		return ""
	end
end

--
function UI.Chat:GetMsgLocalizedText( msgId, tab )

	local text = ""

	if type( msgId ) ~= "number" then
		sys.log( "UI.Chat:GetMsgLocalizedText()[ERROR]: invalid type of the 1-st parameter (\"msgId\"); \"number\" expected, got \"%s\"", type( msgId ) )
		return text
	end

	local msg = self:GetMsg( msgId, tab )
	if not msg then
		sys.log( "UI.Chat:GetMsgLocalizedText()[ERROR]: cannot find msg with id %s", tostring( msgId ) )
		return text
	end

	if msg.type == UI.Chat.msgTypes.PRIVATE_TO or msg.type == UI.Chat.msgTypes.PRIVATE_FROM or msg.type == UI.Chat.msgTypes.CHANNEL then

		local userText	= UI:ShieldSpecSymbolsForMetatext( msg.text )
		return userText

	elseif msg.type == UI.Chat.msgTypes.SYSTEM then

		text = UI:ShieldSpecSymbolsForMetatext( msg.text )
	
	elseif msg.type == UI.Chat.msgTypes.JOIN then

		text = UI:GetStringByName( "chat_playerJoinChannel" )
		text = self:FormatTextDefault( text, msg )		

	-- � �������� ���� ��������� ������� ���� ������ �� ��������; �� ����, ���??
	elseif msg.type == UI.Chat.msgTypes.LEAVE then

		text = UI:GetStringByName( "chat_playerLeaveChannel" )
		text = self:FormatTextDefault( text, msg )		

	elseif msg.type == UI.Chat.msgTypes.LIST then

		text = UI:ShieldSpecSymbolsForMetatext( msg.nickName )

	elseif msg.type == UI.Chat.msgTypes.LIST_TOTAL then

		text = UI:GetStringByName( "chat_totalUsers" )
		text = self:FormatTextDefault( text, msg )			

	elseif msg.type == UI.Chat.msgTypes.IGNORED then

		text = UI:GetStringByName( "chat_playerIgnored" )
		text = self:FormatTextDefault( text, msg )		

	elseif msg.type == UI.Chat.msgTypes.BATTLE_LOG or msg.type == UI.Chat.msgTypes.BATTLE_LOG_WIDE then

		text = UI:ShieldSpecSymbolsForMetatext( msg.text )

	elseif msg.type == UI.Chat.msgTypes.GAMEPLAY then

		text = msg.text

	elseif msg.type == UI.Chat.msgTypes.QUEST then

		text = msg.text

	elseif msg.type == UI.Chat.msgTypes.SYSTEM_WITH_NICKNAMES then

		text = msg.text

	elseif msg.type == UI.Chat.msgTypes.SCREENSHOT or msg.type == UI.Chat.msgTypes.LOBBY_INVITE then

		text = msg.text

	elseif msg.type == UI.Chat.msgTypes.MOTD then

		text = msg.text

	elseif msg.type == UI.Chat.msgTypes.KILL_MESSAGE then

		text = msg.text
		
	elseif msg.type == UI.Chat.msgTypes.SQUAD_FINDER then
		
		text = msg.text

	else
		if msg.text then
			sys.log( "UI.Chat_ListWnd:GetMsgText()[ERROR]: unhandled msg type: %s", tostring( msg.type ) )
		end
	end	

	return text

end  


--
function UI.Chat:GetHistoryPrev()

	if not self.Tabs[ self.currentTabId ] then
		sys.log( "UI.Chat:GetHistoryPrev()[ERROR]: self.currentTabId(%d) out of range", self.currentTabId )
		return
	end

	local tab = self.Tabs[ self.currentTabId ]

	if tab.historyIdx == -1 then
		return ""
	end

	tab.historyIdx = tab.historyIdx - 1
	if tab.historyIdx < 1 then
		tab.historyIdx = 1
	end

	return tab.history[ tab.historyIdx ] or ""

end


--
function UI.Chat:GetHistoryNext()

	if not self.Tabs[ self.currentTabId ] then
		sys.log( "UI.Chat:GetHistoryNext()[ERROR]: self.currentTabId(%d) out of range", self.currentTabId )
		return
	end

	local tab = self.Tabs[ self.currentTabId ]

	if tab.historyIdx == -1 then
		return ""
	end

	local historyCount = #tab.history

	tab.historyIdx = tab.historyIdx + 1
	if tab.historyIdx > historyCount then
		tab.historyIdx = historyCount
	end

	return tab.history[ tab.historyIdx ] or ""

end


--
function UI.Chat:OnAfterActivateWithSlash()

	if not self:IsInInputMode() then
		sys.log( "UI.Chat:OnAfterActivateWithSlash()[ERROR]: not in input mode" )	
	end

	UI.ChatWnd:OnAfterActivateWithSlash()

end


--
function UI.Chat:OnChatPageUpBind()

	if not self:IsVisible() then
		sys.log( "UI.Chat:OnChatPageUpBind()[ERROR]: not visible" )	
		return
	end

	UI.ChatWnd:OnChatPageUpBind()

end


--
function UI.Chat:OnChatPageDownBind()

	if not self:IsVisible() then
		sys.log( "UI.Chat:OnChatPageDownBind()[ERROR]: not visible" )	
		return
	end

	UI.ChatWnd:OnChatPageDownBind()

end


--
function UI.Chat:GetTabCount()

	return #self.Tabs

end


--
function UI.Chat:GetTabUIData( tabType )

	local tabIdx = UI.Chat:GetTabIdx( tabType )

	if not self.Tabs[ tabIdx ] then
		sys.log( "UI.Chat:GetTabUIData()[ERROR]: tab idx %d out of range", tabIdx )
		return nil
	end

	return self.Tabs[ tabIdx ].data

end


--
function UI.Chat:GetTabType( tabIdx )

	if not self.Tabs[ tabIdx ] then
		sys.log( "UI.Chat:GetTabType()[ERROR]: tab idx %d out of range", tabIdx )
		return nil
	end

	return self.Tabs[ tabIdx ].type

end


--
function UI.Chat:GetTabIdx( tabType )

	for tabIdx, tab in pairs( self.Tabs ) do
		if tab.type == tabType then
			return tabIdx
		end
	end

	return -1

end


--
function UI.Chat:IsTabVisible( tabIdx )

	local bVisible = false

	if type( tabIdx ) ~= "number" then
		sys.log( "UI.Chat:IsTabVisible()[ERROR]: invalid type of the 1-st parameter (\"tabIdx\"); \"number\" expected, got \"%s\"", type( tabIdx ) )
		return bVisible
	end

	if not self.Tabs[ tabIdx ] then
		sys.log( "UI.Chat:IsTabVisible()[ERROR]: invalid tab idx %d", tabIdx )
	end

	bVisible = self.Tabs[ tabIdx ].bHidden ~= true

	return bVisible

end


--
function UI.Chat:JoinBattleChannel()

	if _G.GameChat_IsConnected() and network.isMultiplayer then
		local localPlayerInfo = _G.GetPlayerInfo( _G.Game_LocalClientNum() )
		local sessionId = _G.MasterServer_GetSessionId()
		if self.battleChannel ~= nil then 
			--sys.log( "UI.Chat:JoinBattleChannel()[ERROR]: self.battleChannel is not nil." )
			self:LeaveBattleChannel()
		end
		-- players from different teams can talk to each other during practice #0024571
		if localPlayerInfo and sessionId then
			-- note that ai.Gameplay.PRACTICE is no longer being used for multiplayer server-side practice
			-- instead, it's being used for the so-called "first fight" (against special easy bots, client-side)
			-- so, this piece of code is harmless
			local gameMode = _G.GetCurrentGameMode()
			if gameMode == ai.Gameplay.PRACTICE or gameMode == ai.Gameplay.FREE_SPACE then
				UI.Chat.battleChannel = "#battle_" .. _G.U64ToStr( sessionId )
			else
				UI.Chat.battleChannel = "#battle_" .. _G.U64ToStr( sessionId ) .. "_" .. localPlayerInfo.team
			end
			
			self.Tabs[ 1 ].tempWriteChannel = self.Tabs[ 1 ].writeChannel
			self.Tabs[ 1 ].writeChannel = nil
			self.Tabs[ 1 ].writeChannelType = { UI.Chat.ChannelTypes.BATTLE }
			
			--sys.log( "GameChat_Join: %s", UI.Chat.battleChannel )
			_G.GameChat_Join( UI.Chat.battleChannel )
		end
		self:SetTab( self.currentTabId, true )
	end

end


--
function UI.Chat:LeaveBattleChannel()

	if _G.GameChat_IsConnected() then
		if not self.battleChannel then 
			--sys.log( "UI.Chat:LeaveBattleChannel()[ERROR]: self.battleChannel is nil." )
			return
		end
		if self.Tabs[ 1 ].tempWriteChannel then
			self.Tabs[ 1 ].writeChannel = self.Tabs[ 1 ].tempWriteChannel
			self.Tabs[ 1 ].writeChannelType = {}
			self.Tabs[ 1 ].tempWriteChannel = nil
		end
		--sys.log( "GameChat_Leave: %s", self.battleChannel )
		_G.GameChat_Leave( self.battleChannel );
		self.battleChannel = nil
		self:SetTab( self.currentTabId, true )
	end

end


--
function UI.Chat:AddTabSorted( newTab )

	for tabIdx, tab in pairs( self.Tabs ) do
		if tab.type == newTab.type then
			sys.log( "UI.Chat:AddTabSorted()[ERROR]: tab %s already exists", newTab.type )
			return tabIdx
		end
	end

	local selTab = self.Tabs[ self.currentTabId ]

	table.insert( self.Tabs, newTab )

	local function fnSort( tab1, tab2 )

		local sortId1 = tab1.sortId or -1
		local sortId2 = tab2.sortId or -1

		return sortId1 < sortId2

	end

	table.sort( self.Tabs, fnSort )

	local newTabIdx = -1
	local selTabIdx = -1

	for tabIdx, tab in pairs( self.Tabs ) do

		if tab == newTab then
			newTabIdx = tabIdx
		end

		if tab == selTab then
			selTabIdx = tabIdx
		end

	end

	self.currentTabId = selTabIdx

	return newTabIdx

end


--
function UI.Chat:JoinLobbyChannel( bUpdateChatWnd )

	if bUpdateChatWnd == nil then
		bUpdateChatWnd = true
	end

	if not UI.Lobby:IsInLobby() then
		return
	end
	
	UI.Chat:Connect( true )

	if self.lobbyChannel ~= nil then 
		--sys.log( "UI.Chat:JoinBattleChannel()[ERROR]: self.battleChannel is not nil." )
	end

	self.lobbyChannel = UI.Chat.ChanelTypeName.LOBBY .. "_" .. _G.U64ToStr( UI.Lobby:GetMyLobby().lid )
	_G.GameChat_Join( self.lobbyChannel )

	local newTabIdx = UI.Chat:GetTabIdx( "LOBBY" )
	if newTabIdx == -1 then

    	local tab = {}
    	UI:CopyTable( UI.Chat.predefinedTabs.LOBBY, tab )
    	newTabIdx = self:AddTabSorted( tab )
		self:ClearTab( newTabIdx )

	end

	if bUpdateChatWnd then
		UI.ChatWnd:FullUpdate()
	end

end    


--
function UI.Chat:LeaveLobbyChannel()
	if self.lobbyChannel == nil then
		sys.log( "UI.Chat:RemoveSquadTab()[ERROR]: self.battleChannel is nil." )
	else
		local removedTab = self:RemoveTab( "LOBBY" )
		if self.currentTabId == removedTab then
			self:SetTab( 1 )
		end
		--sys.log( "GameChat_Leave: %s", self.squadChannel )
		_G.GameChat_Leave( self.lobbyChannel );
		self.lobbyChannel = nil
		UI.ChatWnd:FullUpdate()
	end
end

--
function UI.Chat:Connect( full )

	if full and self.isInited then
		return
	end

	if not self.isInited then
		-- first connect
		self.isInited = true
		self.battleChannel	= nil
		self.lobbyChannel	= nil
		self.squadChannel	= nil
		self.clanChannel	= nil
		self.tradingChannel = nil
		self.general		= nil
		self.Tabs			= {}
		self.currentTabId	= 0
		self:InitGlobalTab()
		self:ClearMessages()
		self:SetTab( 1 )
	else
		
	end

	if UI.Squad:IsInSquad() then
		UI.Chat:AddSquadTab( false )
	end
	if UI.Clan:IsInClan() then
		UI.Chat:AddClanTab( false )
	end
	if UI.Lobby:IsInLobby() then
		UI.Chat:JoinLobbyChannel( false )
	end

	-- subscribe to tab's channels and init it
	for i = 1, #self.Tabs do
		for k, v in pairs( self.Tabs[ i ]. listenChannels ) do
			--sys.log( "GameChat_Join: %s", v )
			_G.GameChat_Join( v )
		end

		for k, v in pairs( self.Tabs[ i ].listenChannelTypes ) do
			for kk, vv in pairs( UI.Chat.ChannelTypes ) do
				if v == vv then
					if UI.Chat.ChannelTypesVar[ kk ] and self[ UI.Chat.ChannelTypesVar[ kk ] ] then
						--sys.log( "GameChat_Join: %s", self[ UI.Chat.ChannelTypesVar[ kk ] ] )
						_G.GameChat_Join( self[ UI.Chat.ChannelTypesVar[ kk ] ] )
					end
				end
			end
		end

	end

	UI.ChatWnd:FullUpdate()

end


--
function UI.Chat:Disconnect()

	self.isInited = false
	self.Tabs = {}
	self.currentTabId = 0
	self:ClearMessages()
	UI.ChatWnd:ClearTabs()

end


--
function UI.Chat:GetCurrentTab()

	return self.currentTabId

end


--
function UI.Chat:SetTab( tabIndex, force )

	if self.currentTabId ~= tabIndex or force then

		local tempTabIndex = nil
		if self.Tabs[ tabIndex ].type == "BATTLE_LOG" then
			tempTabIndex = tabIndex
			tabIndex = 1
		end

		if self.Tabs[ tabIndex ].writeChannel then
			--sys.log( "GameChat_SetChannel: %s", self.Tabs[ tabIndex ].writeChannel )
			_G.GameChat_SetChannel( self.Tabs[ tabIndex ].writeChannel )
		else
			if self.Tabs[ tabIndex ].writeChannelType ~= nil and self.Tabs[ tabIndex ].writeChannelType[ 1 ] then
				for kk, vv in pairs( UI.Chat.ChannelTypes ) do
					if self.Tabs[ tabIndex ].writeChannelType[ 1 ] == vv then
						if UI.Chat.ChannelTypesVar[ kk ] and self[ UI.Chat.ChannelTypesVar[ kk ] ] then
							_G.GameChat_SetChannel( self[ UI.Chat.ChannelTypesVar[ kk ] ] )
						end
					end
				end
			end
		end

		if tempTabIndex then
			tabIndex = tempTabIndex
		end

		self.currentTabId = tabIndex
		UI.ChatWnd:ChangeTab( tabIndex )

	end

end


--
function UI.Chat:AddSquadTab( bUpdateChatWnd )

	if bUpdateChatWnd == nil then
		bUpdateChatWnd = true
	end

	UI.Chat:Connect( true )

	if self.squadChannel ~= nil then
		--sys.log( "UI.Chat:RemoveSquadTab()[ERROR]: self.battleChannel is not nil." )
	else

		self.squadChannel = UI.Chat.ChanelTypeName.SQUAD .. "_" .. _G.U64ToStr( UI.Squad:GetSquadId() )
		--sys.log( "GameChat_Join: %s", self.squadChannel )
		_G.GameChat_Join( self.squadChannel )

		local tab = {}
		UI:CopyTable( UI.Chat.predefinedTabs.SQUAD, tab )
		local newTabIdx = self:AddTabSorted( tab )

    	if bUpdateChatWnd then
    		UI.ChatWnd:FullUpdate()
    	end

    	self:ClearTab( newTabIdx )

	end

end



--
function UI.Chat:RemoveSquadTab()

	if self.squadChannel == nil then
		sys.log( "UI.Chat:RemoveSquadTab()[ERROR]: self.battleChannel is nil." )
	else
		local removedTab = self:RemoveTab( "SQUAD" )
		if self.currentTabId == removedTab then
			self:SetTab( 1 )
		end
		--sys.log( "GameChat_Leave: %s", self.squadChannel )
		_G.GameChat_Leave( self.squadChannel );
		self.squadChannel = nil
		UI.ChatWnd:FullUpdate()
	end

end


--
function UI.Chat:AddClanTab( bUpdateChatWnd )

	if bUpdateChatWnd == nil then
		bUpdateChatWnd = true
	end

	UI.Chat:Connect( true )

	local clanChannel = UI.Chat.ChanelTypeName.CLAN .. "_" .. _G.U64ToStr( UI.Clan:GetCid() )

	if self.clanChannel ~= clanChannel then

		if self.clanChannel then
			self:RemoveClanTab()
		end

		self.clanChannel = clanChannel

    	local tab = {}
    	UI:CopyTable( UI.Chat.predefinedTabs.CLAN, tab )
    	local newTabIdx = self:AddTabSorted( tab )

		self:ClearTab( newTabIdx )

	end	
	
	--sys.log( "GameChat_Join: %s", self.clanChannel )
	_G.GameChat_Join( self.clanChannel )

	if bUpdateChatWnd then
		UI.ChatWnd:FullUpdate()
	end

end


--
function UI.Chat:RemoveClanTab()

	if self.clanChannel == nil then
		sys.log( "UI.Chat:RemoveClanTab()[ERROR]: self.clanChannel is nil." )
	else
		local removedTab = self:RemoveTab( "CLAN" )
		if self.currentTabId == removedTab then
			self:SetTab( 1 )
		end
		--sys.log( "GameChat_Leave: %s", self.clanChannel )
		_G.GameChat_Leave( self.clanChannel );
		self.clanChannel = nil
		UI.ChatWnd:FullUpdate()
	end

end


--
function UI.Chat:UpdateTradingTab( bUpdateChatWnd )

	if bUpdateChatWnd == nil then
		bUpdateChatWnd = true
	end

	UI.Chat:Connect( true )

	local tradingChannel = UI.Chat.ChanelTypeName.TRADING

	if self.tradingChannel ~= tradingChannel then

    	if self.tradingChannel ~= nil then
    		_G.GameChat_Leave( self.tradingChannel )
    	end

		self.tradingChannel = tradingChannel

		local tradingTabIdx = -1

		for tabIdx, tab in pairs( self.Tabs ) do
			if tab.type == "TRADING" then
				tradingTabIdx = tabIdx
				break
			end
		end

		if tradingTabIdx == -1 then
    		local tab = {}
    		UI:CopyTable( UI.Chat.predefinedTabs.TRADING, tab )
    		tradingTabIdx = self:AddTabSorted( tab )
			self:ClearTab( tradingTabIdx )
		end

	end	
	
	--sys.log( "GameChat_Join: %s", self.tradingChannel )
	_G.GameChat_Join( self.tradingChannel )

	self:UpdateTradingTabVisibility( false )

	if bUpdateChatWnd then
		UI.ChatWnd:FullUpdate()
	end

end


--
function UI.Chat:UpdateTradingTabVisibility( bUpdateChatWnd )

	if bUpdateChatWnd == nil then
		bUpdateChatWnd = true
	end

	for tabIdx, tab in pairs( self.Tabs ) do

		if tab.type == "TRADING" then

			local bHidden = _G.GetCurrentGameMode() ~= ai.Gameplay.NONE

			if bHidden ~= tab.bHidden then

				tab.bHidden = bHidden

            	if bUpdateChatWnd then
            		UI.ChatWnd:FullUpdate()
            	end

			end

			break

		end

	end

end


--
function UI.Chat:GetMsgTypeColor( msgType )
	if msgType == self.msgTypes.GAMEPLAY then
		return self.colorIds.YELL
	elseif msgType == self.msgTypes.MOTD then
		return self.colorIds.GUILD
	elseif msgType == self.msgTypes.PRIVATE_TO or msgType == self.msgTypes.PRIVATE_FROM then
		return self.colorIds.WHISPER
	elseif msgType == self.msgTypes.SYSTEM then
		return self.colorIds.SYSTEM
	elseif msgType == self.msgTypes.BATTLE_LOG_WIDE then
		return self.colorIds.BATTLE_LOG
	elseif msgType == self.msgTypes.JOIN then
		return self.colorIds.CHANNEL_JOIN
	elseif msgType == self.msgTypes.LEAVE then
		return self.colorIds.CHANNEL_LEAVE
	elseif msgType == self.msgTypes.IGNORED then
		return self.colorIds.IGNORED
	elseif msgType == self.msgTypes.LIST then
		return self.colorIds.CHANNEL_LIST
	elseif msgType == self.msgTypes.LIST_TOTAL then
		return self.colorIds.CHANNEL_LIST
	elseif msgType == self.msgTypes.QUEST then
		return self.colorIds.SYSTEM
	elseif msgType == self.msgTypes.SYSTEM_WITH_NICKNAMES then
		return self.colorIds.SYSTEM
	elseif msgType == self.msgTypes.KILL_MESSAGE then
		return self.colorIds.SAY
	elseif msgType == self.msgTypes.SCREENSHOT or msgType == self.msgTypes.LOBBY_INVITE or msgType == self.msgTypes.SQUAD_FINDER then
		return self.colorIds.SYSTEM
	end
	sys.log( "UI.Chat:GetMsgTypeColor()[ERROR]: unknown message type %d", msgType )
	return 1
end

--
function UI.Chat:GetHidenTabData()
	return self.Tabs[ 0 ]
end

-- -------------------------------------
-- const
-- -------------------------------------

UI.Chat.MAX_MSGS	  = 200
UI.Chat.MAX_HISTORY	  = 10
UI.Chat.MAX_TABS  	  = 4
UI.Chat.Tabs          = {}

UI.Chat.msgTypes =
{
	PRIVATE_FROM		= 1,
	PRIVATE_TO			= 2,
	CHANNEL				= 3,
	SYSTEM				= 4,
	JOIN				= 5,
	LEAVE				= 6,
	LIST				= 7,
	LIST_TOTAL			= 8,
	IGNORED				= 9,
	BATTLE_LOG			= 10,
	BATTLE_LOG_WIDE		= 11,
	GAMEPLAY 			= 12,
	MOTD 				= 13,
	QUEST 				= 14,
	SYSTEM_WITH_NICKNAMES = 15,
	SCREENSHOT 			= 16,
	LOBBY_INVITE 		= 17,
	KILL_MESSAGE 		= 18,
	TRADING				= 19,
	SQUAD_FINDER		= 20,
}

UI.Chat.colorIds =
{
	SYSTEM			= 1,
	IGNORED			= 2,
	SAY				= 3,
	PARTY			= 4,
	ENEMY			= 5,
	RAID			= 6,
	GUILD			= 7,
	YELL			= 8,
	WHISPER			= 9,
	CHANNEL_JOIN	= 10,
	CHANNEL_LEAVE	= 11,
	CHANNEL_LIST	= 12,
	CHANNEL_NOTICE	= 13,
	BATTLE_LOG		= 14,
	RED				= 15,
	SCRIPTED_REWARD	= 16,
	SCRIPTED_EVENT	= 17,
}

UI.Chat.ChannelTypes = 
{
	GENERAL			= 1,
	BATTLE			= 2,
	SQUAD			= 3,
	CLAN 			= 4,
	LOBBY			= 5,
	BATTLE_LOG		= 6,
	SYSTEM			= 7,
	GAMEPLAY 		= 8,
	PRIVATE 		= 9,
	IGNORED 		= 10,
	QUEST  			= 11,
	KILL_MESSAGE 	= 12,
	TRADING			= 13,
}

UI.Chat.ChanelTypeName =
{
	GENERAL = "#general",
	BATTLE  = "#battle",
	SQUAD	= "#squad",
	CLAN    = "#clan",
	LOBBY   = "#lobby",
	TRADING	= "#trading",
}

UI.Chat.ChannelTypesVar = 
{
	GENERAL			= "general",
	BATTLE			= "battleChannel",
	SQUAD			= "squadChannel",
	CLAN			= "clanChannel",
	LOBBY			= "lobbyChannel",
	TRADING			= "tradingChannel",
}

UI.Chat.predefinedTabs = 
{
	GLOBAL = 
	{ 
		listenChannels = { "#general_" }, -- rewrite after init
		listenChannelTypes = { UI.Chat.ChannelTypes.BATTLE, UI.Chat.ChannelTypes.SQUAD, UI.Chat.ChannelTypes.CLAN, UI.Chat.ChannelTypes.LOBBY, UI.Chat.ChannelTypes.SYSTEM, UI.Chat.ChannelTypes.GAMEPLAY,
			UI.Chat.ChannelTypes.PRIVATE, UI.Chat.ChannelTypes.IGNORED, UI.Chat.ChannelTypes.QUEST, UI.Chat.ChannelTypes.KILL_MESSAGE }, 
		writeChannel = "#general_", -- rewrite after init
		writeChannelType = {},
		data = { Name = "chat_label" }, -- rewrite after init
		type = "GLOBAL",
		sortId = 1,
	},
	WHISPER =
	{
		listenChannels = {},
		listenChannelTypes = { UI.Chat.ChannelTypes.PRIVATE, UI.Chat.ChannelTypes.SYSTEM, UI.Chat.ChannelTypes.IGNORED },
		writeChannel = nil,
		writeChannelType = {},
		data = { Name = "chat_labelWHISPER" },
		type = "WHISPER",
		sortId = 2,
	},
	TRADING = 
	{ 
		listenChannels = {},
		listenChannelTypes = { UI.Chat.ChannelTypes.TRADING, UI.Chat.ChannelTypes.PRIVATE, UI.Chat.ChannelTypes.SYSTEM, UI.Chat.ChannelTypes.IGNORED },
		writeChannel = nil,
		writeChannelType = { UI.Chat.ChannelTypes.TRADING },
		data = { Name = "chat_trading" },
		type = "TRADING",
		sortId = 3,
	},
	BATTLE_LOG = 
	{ 
		listenChannels = {}, -- rewrite after init
		listenChannelTypes = { UI.Chat.ChannelTypes.BATTLE_LOG }, 
		writeChannel = "", -- rewrite after init
		writeChannelType = {},
		data = { Name = "chat_labelBATTLE_LOG" }, -- rewrite after init
		type = "BATTLE_LOG",
		sortId = 4,
	},
	CLAN = 
	{
		listenChannels = {}, 
		listenChannelTypes = { UI.Chat.ChannelTypes.BATTLE, UI.Chat.ChannelTypes.SQUAD, UI.Chat.ChannelTypes.CLAN, UI.Chat.ChannelTypes.LOBBY, UI.Chat.ChannelTypes.SYSTEM, 
			UI.Chat.ChannelTypes.PRIVATE, UI.Chat.ChannelTypes.IGNORED },
		writeChannel = nil,
		writeChannelType = { UI.Chat.ChannelTypes.CLAN },
		data = { Name = "chat_labelCLAN" },
		type = "CLAN",
		sortId = 5,
	},
	SQUAD = 
	{
		listenChannels = {}, 
		listenChannelTypes = { UI.Chat.ChannelTypes.BATTLE, UI.Chat.ChannelTypes.SQUAD, UI.Chat.ChannelTypes.CLAN, UI.Chat.ChannelTypes.LOBBY, UI.Chat.ChannelTypes.SYSTEM, 
			UI.Chat.ChannelTypes.PRIVATE, UI.Chat.ChannelTypes.IGNORED },
		writeChannel = nil,
		writeChannelType = { UI.Chat.ChannelTypes.SQUAD },
		data = { Name = "chat_labelSQUAD" },
		type = "SQUAD",
		sortId = 6,
	},
	LOBBY = 
	{
		listenChannels = {}, 
		listenChannelTypes = { UI.Chat.ChannelTypes.BATTLE, UI.Chat.ChannelTypes.SQUAD, UI.Chat.ChannelTypes.CLAN, UI.Chat.ChannelTypes.LOBBY, UI.Chat.ChannelTypes.SYSTEM,
			UI.Chat.ChannelTypes.PRIVATE, UI.Chat.ChannelTypes.IGNORED },
		writeChannel = nil,
		writeChannelType = { UI.Chat.ChannelTypes.LOBBY },
		data = { Name = "chat_labelLOBBY" },
		type = "LOBBY",
		sortId = 7,
	},
	HIDEN = 
	{
		listenChannels = {}, 
		listenChannelTypes = { UI.Chat.ChannelTypes.BATTLE, UI.Chat.ChannelTypes.CLAN, UI.Chat.ChannelTypes.LOBBY, UI.Chat.ChannelTypes.GAMEPLAY, UI.Chat.ChannelTypes.IGNORED, 
			UI.Chat.ChannelTypes.SYSTEM, UI.Chat.ChannelTypes.PRIVATE, UI.Chat.ChannelTypes.SQUAD, UI.Chat.ChannelTypes.IGNORED, UI.Chat.ChannelTypes.KILL_MESSAGE, UI.Chat.ChannelTypes.QUEST },
		writeChannel = nil,
		writeChannelType = nil,
		data = { Name = "chat_labelHiden" },
		type = "HIDEN",
	},
}

-- -------------------------------------
-- vars
-- -------------------------------------

UI.Chat.msgs			= {}
UI.Chat.firstMsgId		= -1
UI.Chat.numMsgs			= 0
UI.Chat.history			= {}
UI.Chat.historyIdx		= -1
UI.Chat.isInited		= false
UI.Chat.currentTabId	= 0
UI.Chat.battleChannel	= nil
UI.Chat.squadChannel	= nil
UI.Chat.general			= nil
UI.Chat.currentChannel	= nil

-- -------------------------------------
-- work functions
-- -------------------------------------

--
function UI.Chat:RemoveTab( tabType )
	for k, v in pairs( self.Tabs ) do
		if v.type == tabType then
			table.remove( self.Tabs, k )
			return k
		end
	end
end

--
function UI.Chat:CreateEmptyMsg()

	local msg = {}

	msg.id			= -1
	msg.type		= self.msgTypes.SYSTEM
	msg.color		= self:GetMsgTypeColor( msg.type )
	msg.uid			= UI.INVALID_U64_ID
	msg.nickName	= ""
	msg.channel		= ""
	msg.text		= ""
	msg.params		= {}	-- ����� ���� ������, � ����������� �� ���� ���������

	return msg

end


--
function UI.Chat:AddMsgInternal( msg )

	if not self.isInited then
		self:Connect( true )
	end

	local isAdd = false

	for i = 0, #self.Tabs do

		local tab = self.Tabs[ i ]

		if self:IsTabNeedMsg( i, msg ) then

			--sys.log( "Add message \"%s\" to Tab %d", msg.text, i )
			isAdd = true

			if tab.numMsgs == 0 then

				tab.numMsgs = 1
				tab.firstMsgId = 1

			else

				if tab.numMsgs < UI.Chat.MAX_MSGS then
					tab.numMsgs = tab.numMsgs + 1
				else
					tab.msgs[ tab.firstMsgId ] = nil
					tab.firstMsgId = tab.firstMsgId + 1
				end

			end

			local msgId = tab.firstMsgId + tab.numMsgs - 1

			tab.msgs[ msgId ] = UI:CopyTable2( msg )
			msg.id = msgId

		end

	end

	if isAdd then
		UI:SendUiEvent( UI.EV_CHAT_MSG, UI.INVALID_UI_HANDLE, UI.INVALID_UI_HANDLE, UI.DELIVER_IMMEDIATE, 0, 0, 0, 0 )
	end

end


--
function UI.Chat:FormatTextDefault( text, msg )

	local tags =
	{
		player		= UI:ShieldSpecSymbolsForMetatext( msg.nickName ),
		channel		= msg.channel,
		time		= UI:Time2Str45( msg.params.ignoreTime or 0 ),	-- ��� ������� �������� #0086155(0513260)
		usersCount	= tostring( msg.params.usersCount or 0 ),
	}

	return string.gsub( text, "%$([%w_]+)%$", tags )	

end


--
function UI.Chat:AddHistory( text )

	if not self.Tabs[ self.currentTabId ] then
		sys.log( "UI.Chat:AddHistory()[ERROR]: self.currentTabId(%d) out of range", self.currentTabId )
		return
	end

	local tab = self.Tabs[ self.currentTabId ]

	-- ���� ����� ����� �� ������ ��� ����������� � �������, �� ��� ��������� ������
	for idx, historyText in pairs( tab.history ) do
		if historyText == text then
			table.remove( tab.history, idx )
			break			
		end
	end

	table.insert( tab.history, text )

	local historyCount = #tab.history
	if historyCount > self.MAX_HISTORY then
		table.remove( tab.history, 1 )
		historyCount = historyCount - 1
	end

	tab.historyIdx = historyCount + 1	-- "+1", �.�. ���� ����� ������ �������� �� �������, � ��� ���� ����� ��� ��������� ���������� ������� ��������� �� ��������� ��������

end


--
function UI.Chat:GetChannelTypeByMsg( msg )

	if msg.type == self.msgTypes.BATTLE_LOG then
		return UI.Chat.ChannelTypes.BATTLE
	end

	if msg.type == self.msgTypes.BATTLE_LOG_WIDE then
		return UI.Chat.ChannelTypes.BATTLE_LOG
	end

	if msg.type == self.msgTypes.SYSTEM then
		return UI.Chat.ChannelTypes.SYSTEM
	end

	if msg.type == self.msgTypes.GAMEPLAY then
		return UI.Chat.ChannelTypes.GAMEPLAY
	end

	if msg.type == self.msgTypes.QUEST then
		return UI.Chat.ChannelTypes.QUEST
	end

	if msg.type == self.msgTypes.IGNORED then
		return UI.Chat.ChannelTypes.IGNORED
	end

	if msg.type == self.msgTypes.SYSTEM_WITH_NICKNAMES then
		return UI.Chat.ChannelTypes.SYSTEM
	end

	if msg.type == self.msgTypes.SCREENSHOT then
		return UI.Chat.ChannelTypes.SYSTEM
	end

	if msg.type == self.msgTypes.LOBBY_INVITE then
		return UI.Chat.ChannelTypes.SYSTEM
	end

	if msg.type == self.msgTypes.PRIVATE_FROM or msg.type == self.msgTypes.PRIVATE_TO then
		return UI.Chat.ChannelTypes.PRIVATE
	end

	if msg.type == self.msgTypes.KILL_MESSAGE then
		return UI.Chat.ChannelTypes.KILL_MESSAGE
	end
	
	if msg.type == self.msgTypes.SQUAD_FINDER then
		return UI.Chat.ChannelTypes.SYSTEM
	end	

	if msg.channel then 
		local channelName = msg.channel
		for k, v in pairs( UI.Chat.ChanelTypeName ) do
			if string.sub( channelName, 1, string.len( v ) ) == v then
				return UI.Chat.ChannelTypes[ k ]
			end
		end
	end

end


--
function UI.Chat:IsTabNeedMsg( tabIndex, msg )

	-- check for battle log
	if msg.type == self.msgTypes.BATTLE_LOG_WIDE then
		if self.Tabs[ tabIndex ].type == "BATTLE_LOG" then
			return true
		end
	end

	-- check by channel name
	if self.Tabs[ tabIndex ].listenChannels then
		for k, v in pairs( self.Tabs[ tabIndex ].listenChannels ) do
			if msg.channel == v then
				return true
			end
		end
	end

	-- check by channel type
	local channelType = self:GetChannelTypeByMsg( msg )
	if msg.channel and self.Tabs[ tabIndex ].listenChannelTypes then
		for k, v in pairs( self.Tabs[ tabIndex ].listenChannelTypes ) do
			if channelType == v then
				return true
			end
		end
	end

	return false

end

--
function UI.Chat:InitGlobalTab( force )
	-- unsubscribe
	if self.Tabs and self.Tabs[ 1 ] then
		-- if we in battle
		if self.Tabs[ 1 ].tempWriteChannel then
			--sys.log( "GameChat_Leave: %s", self.Tabs[ 1 ].tempWriteChannel )
			_G.GameChat_Leave( self.Tabs[ 1 ].tempWriteChannel );
		else
			--sys.log( "GameChat_Leave: %s", self.Tabs[ 1 ].writeChannel )
			if self.Tabs[ 1 ].writeChannel then
				_G.GameChat_Leave( self.Tabs[ 1 ].writeChannel );
			end
		end
	end

	if self.Tabs == nil then
		self.Tabs = {}
	end

	if self.Tabs[ 1 ] == nil then
		self.Tabs[ 1 ] = {}
		UI:CopyTable( UI.Chat.predefinedTabs.GLOBAL, self.Tabs[ 1 ] )
	end

	if self.Tabs[ 2 ] == nil then
		self.Tabs[ 2 ] = {}
		UI:CopyTable( UI.Chat.predefinedTabs.BATTLE_LOG, self.Tabs[ 2 ] )
	end

	if self.Tabs[ 0 ] == nil then
		self.Tabs[ 0 ] = {}
		UI:CopyTable( UI.Chat.predefinedTabs.HIDEN, self.Tabs[ 0 ] )
		self:ClearTab( 0 )
	end

	local chat = UI.Chat:GetGlobalChannelLanguage()
	
	-- subscribe
	if self.Tabs[ 1 ].tempWriteChannel then
		self.Tabs[ 1 ].tempWriteChannel = "#general_"..chat
		self.Tabs[ 1 ].listenChannels = { "#general_"..chat  }
		self.Tabs[ 1 ].data = { Name = "chat_label"..chat }
		if force then
			--sys.log( "GameChat_Join: %s", self.Tabs[ 1 ].tempWriteChannel )
			_G.GameChat_Join( self.Tabs[ 1 ].tempWriteChannel )
			if self:GetCurrentTab() == 1 then
				self:SetTab( 1, true )
			end
		end
	else
		self.Tabs[ 1 ].listenChannels = { "#general_"..chat  }
		self.Tabs[ 1 ].writeChannel = "#general_"..chat
		self.Tabs[ 1 ].data = { Name = "chat_label"..chat }
		if force then
			--sys.log( "GameChat_Join: %s", self.Tabs[ 1 ].listenChannels[ 1 ] )
			_G.GameChat_Join( self.Tabs[ 1 ].listenChannels[ 1 ] )
			if self:GetCurrentTab() == 1 then
				self:SetTab( 1, true )
			end
		end
	end

	local bWisperTabFound = false
	for tabIdx, tab in pairs( self.Tabs ) do
		if tab.type == "WHISPER" then
			bWisperTabFound = true
			break
		end
	end
	if not bWisperTabFound then
		local whisperTabIdx = self:AddTabSorted( UI:CopyTable2( UI.Chat.predefinedTabs.WHISPER ) )
		self:ClearTab( whisperTabIdx )
	end

	UI.Chat:UpdateTradingTab( false )

	if force then
		UI.ChatWnd:FullUpdate()
	end	

end

--
function UI.Chat:GetGlobalChannelLanguage()
	if _G.GetProfileTable then
		local profile = _G.GetProfileTable()
		local availableLanguage = UI.Chat:GetSupportedGlobalChannels()
		local language = "ENGLISH"
		-- find in profile
		if profile.chat_global_language then
			for k,v in pairs( availableLanguage ) do
				if v == profile.chat_global_language then
					language = profile.chat_global_language
					return language
				end
			end
		end
		-- try to set by language
		local gameLang = cvars.cl_language
		for k,v in pairs( availableLanguage ) do
			if v == gameLang then
				language = gameLang
				return language
			end
		end
		return UI.Chat:GetDefaultGlobalChannels()
	else
		return UI.Chat:GetDefaultGlobalChannels()
	end
end

--
function UI.Chat:GetSupportedGlobalChannels()
	return { "ENGLISH", "RUSSIAN", "CHINESE", "GERMAN", "ITALIAN", "FRENCH", "SPANISH", "JAPANESE", "PORTUGUESE", "TURKISH", "POLISH", "HUNGARIAN", "CZECH", "UKRAINIAN" }
end

--
function UI.Chat:GetDefaultGlobalChannels()
	return "ENGLISH"
end


--
function UI.Chat:ReplacePlayerMsg( uid, chatType )

	if type( uid ) ~= "userdata" then
		sys.log( "UI.Chat:ReplacePlayerMsg()[ERROR]: invalid type of the 1-st parameter (\"uid\"); \"userdata\" (u64) expected, got \"%s\"", type( uid ) )
		return
	end

	if type( chatType ) ~= "number" then
		sys.log( "UI.Chat:ReplacePlayerMsg()[ERROR]: invalid type of the 2-nd parameter (\"chatType\"); \"number\" (u64) expected, got \"%s\"", type( chatType ) )
		return
	end

	local text = UI:GetStringByName( "chat_msg_deleted" )
	local bChanges = false

	for tabIdx = 1, #self.Tabs do

		local tab = self.Tabs[ tabIdx ]
		
		if self:IsTabNeedReplaceMsg( tab.type, chatType ) then

			for msgIdx = 1, tab.numMsgs do
				
				local msg = tab.msgs[ msgIdx ]

				if msg.uid == uid then

					local needReplace = string.find( msg.channel, self.ChanelTypeName.GENERAL ) or string.find( msg.channel, self.ChanelTypeName.TRADING )

					if needReplace then
						msg.text = text
						msg.color = self.colorIds.SYSTEM
						bChanges = true
					end

				end

			end

		end

	end

	if bChanges then
		UI.ChatWnd:FullUpdate()
	end

end


--
function UI.Chat:IsTabNeedReplaceMsg( tabType, chatType )

	if chatType == _G.MasterServer.ReplaceChatMsg.RCM_GENERAL then
		return tabType == "GLOBAL"
	elseif chatType == _G.MasterServer.ReplaceChatMsg.RCM_TRADING then
		return tabType == "TRADING"
	elseif chatType == _G.MasterServer.ReplaceChatMsg.RCM_RCM_GENERAL_AND_TRADING then
		return tabType == "GLOBAL" or tabType == "TRADING"
	end

	return false

end
-- === GODMODE_MOD_CHAT_V3 ===
_G.ModCfg = _G.ModCfg or {
    bots = 11,
    ai = "Mod_Smart_T5",
    currentGroup = "pvp",
    startMethod = "MM_QUEUE",
    liveAuto = true,
    allMapsMode = false,
    mapIdx = 1,
    modeIdx = 1,
    brawlIdx = 1,
    iceTierIdx = 3,
    pveMission = "",
    bossIdx = 1,
    waveScale = 1.0,
    randomBoss = false,
    groups = {
        pvp      = { allyBots=5, enemyBots=6, allyAi="Mod_Smart_T3", enemyAi="Mod_Smart_T5" },
        coop     = { allyBots=0, enemyBots=7, allyAi="Mod_Smart_T3", enemyAi="Mod_Smart_T5" },
        practice = { allyBots=0, enemyBots=7, allyAi="Mod_Smart_T3", enemyAi="Mod_Smart_T5" },
        brawl    = { allyBots=5, enemyBots=6, allyAi="Mod_Smart_T3", enemyAi="Mod_Smart_T5" },
        pve      = { teamBots=3, teamAi="Mod_Smart_T5", enemyAi="Mod_Nightmare_TX" },
        boss     = { teamBots=7, teamAi="Mod_Smart_T5", enemyAi="Mod_Nightmare_TX" },
    },
    dmg = 1.0,
    resp = 1.0,
    ff = false,
    bal = false,
    noresp = false,
    map = "s1338_devilsjaw",
    mode = 4,
    ship = {
        godMode = false,
        hullMult = 1.0,
        shieldMult = 1.0,
        dmgMult = 1.0,
        speedMult = 1.0,
        energyMult = 1.0,
    },
}

UI.Mod = rawget(UI, "Mod") or {}

function UI.Mod:Msg( chatObj, s )
    if chatObj and chatObj.AddSystemMessage then
        chatObj:AddSystemMessage( "[MOD] " .. tostring(s) )
    end
end

function UI.Mod:ResolveAi( name )
    if not name or name == "" then return _G.ModCfg.ai end
    local low = string.lower(name)
    local aliases = {
        targets = "Mod_Targets", ["1"] = "Mod_Targets",
        t3 = "Mod_Smart_T3", ["2"] = "Mod_Smart_T3",
        t5 = "Mod_Smart_T5", ["3"] = "Mod_Smart_T5",
        nightmare = "Mod_Nightmare_TX", nm = "Mod_Nightmare_TX", ["4"] = "Mod_Nightmare_TX",
        portal = "BotsPortal_T5",
        bzs5 = "BotsBZS_T5",
        bzs4 = "BotsBZS_T4",
        bzs3 = "BotsBZS_T3",
        lobby3 = "BotsLobby3",
        easy = "Easy",
        medium = "Medium",
        hard = "Hard",
        harder = "Harder",
        harder_aid = "Harder_AID",
        default = "Default",
    }
    if aliases[low] then
        local target = aliases[low]
        if type(_G.AiPreset) ~= "table" or _G.AiPreset[target] ~= nil then
            return target
        end
    end
    if type(_G.AiPreset) == "table" then
        for k, v in pairs(_G.AiPreset) do
            if type(k) == "string" and string.lower(k) == low then return k end
        end
        for k, v in pairs(_G.AiPreset) do
            if type(k) == "string" and string.find(string.lower(k), low, 1, true) then return k end
        end
    end
    if UI.ModPanelWnd and type(UI.ModPanelWnd.GetAiPresets) == "function" then
        for _, k in ipairs(UI.ModPanelWnd:GetAiPresets()) do
            if string.lower(k) == low or string.find(string.lower(k), low, 1, true) then
                return k
            end
        end
    end
    return nil
end

function UI.Mod:GetPveList()
    if UI.ModPanelWnd and type(UI.ModPanelWnd.GetPveMissions) == "function" then
        return UI.ModPanelWnd:GetPveMissions()
    end
    local list, seen = {}, {}
    if type(_G.AvailableLobbySettings) == "table" then
        for _, entry in ipairs(_G.AvailableLobbySettings) do
            if type(entry.levelName) == "string" and string.sub(entry.levelName, 1, 4) == "pve." then
                local m = string.sub(entry.levelName, 5)
                if not seen[m] then seen[m] = true; table.insert(list, m) end
            end
        end
    end
    table.sort(list)
    return list
end

function UI.Mod:GetPvpMaps()
    if UI.ModPanelWnd and type(UI.ModPanelWnd.GetAllMaps) == "function" then
        return UI.ModPanelWnd:GetAllMaps()
    end
    local list, seen = {}, {}
    if type(_G.AvailableLobbySettings) == "table" then
        for _, entry in ipairs(_G.AvailableLobbySettings) do
            if type(entry.levelName) == "string" and string.sub(entry.levelName, 1, 4) ~= "pve." then
                if not seen[entry.levelName] then seen[entry.levelName] = true; table.insert(list, entry.levelName) end
            end
        end
    end
    table.sort(list)
    return list
end

function UI.Mod:HandleCommand( chatObj, text )
    local args = {}
    for w in string.gmatch(text, "%S+") do table.insert(args, w) end
    if #args == 0 then return false end
    local cmd = string.lower(args[1])

    local known = {
        ["/mod"]=1, ["/ui"]=1, ["/panel"]=1, ["/modhelp"]=1, ["/status"]=1,
        ["/pvp"]=1, ["/coop"]=1, ["/train"]=1, ["/brawl"]=1, ["/pve"]=1, ["/ow"]=1,
        ["/custom"]=1, ["/maps"]=1, ["/bots"]=1, ["/ai"]=1, ["/dmg"]=1, ["/resp"]=1,
        ["/ff"]=1, ["/bal"]=1, ["/noresp"]=1, ["/buff"]=1,
        ["/god"]=1, ["/ship"]=1, ["/group"]=1, ["/live"]=1,
        ["/allybots"]=1, ["/enemybots"]=1, ["/teambots"]=1,
        ["/allyai"]=1, ["/enemyai"]=1, ["/teamai"]=1,
        ["/boss"]=1, ["/startboss"]=1
    }
    if not known[cmd] then return false end

    if cmd == "/ui" or cmd == "/panel" then if UI.ModPanelWnd then UI.ModPanelWnd:Toggle() end return true end
    if cmd == "/mod" or cmd == "/modhelp" then
        self:Msg(chatObj, "=== GODMODE MOD v7.0 ===")
        self:Msg(chatObj, "Modes: /group <pvp|coop|practice|brawl|pve|boss> | /pvp | /coop | /brawl | /ow | /pve [list|num|name] | /custom [bots] [ai] [map]")
        self:Msg(chatObj, "Teams: /allybots <0..15> | /enemybots <0..16> | /teambots <0..11> | /allyai <preset> | /enemyai <preset> | /teamai <preset>")
        self:Msg(chatObj, "Live & Rules: /live (apply bots/AI in battle) | /bots <0-31> | /ai <targets|t3|t5|nightmare|portal|list> | /dmg <num> | /resp <num>")
        self:Msg(chatObj, "God/Ship: /god <0|1> | /ship <hull|shield|dmg|speed|energy|overdrive|reset> [mult]")
        self:Msg(chatObj, "Boss & Buffs: /boss <list|num|name> | /startboss [num|name] | /buff <1|2> | /maps | /status")
        return true
    end

    if cmd == "/status" then
        local grp = UI.ModPanelWnd and UI.ModPanelWnd:GetGroup() or tostring(_G.ModCfg.currentGroup)
        local g = UI.ModPanelWnd and UI.ModPanelWnd:GetGroupCfg() or {}
        local s = _G.ModCfg.ship or {}
        self:Msg(chatObj, string.format("Group=%s | Ally=%s(%s) | Enemy=%s(%s) | Team=%s(%s) | God=%s | Hull=%.1fx Dmg=%.1fx Spd=%.1fx",
            tostring(grp), tostring(g.allyBots or 0), tostring(g.allyAi or "-"),
            tostring(g.enemyBots or 0), tostring(g.enemyAi or "-"),
            tostring(g.teamBots or 0), tostring(g.teamAi or "-"),
            tostring(s.godMode), tonumber(s.hullMult or 1), tonumber(s.dmgMult or 1), tonumber(s.speedMult or 1)))
        return true
    end

    if cmd == "/group" then
        local gName = args[2] and string.lower(args[2]) or ""
        if UI.ModPanelWnd and UI.ModPanelWnd:SetGroup(gName) then
            self:Msg(chatObj, "Active group set to: " .. gName)
        else
            self:Msg(chatObj, "Usage: /group <pvp|coop|practice|brawl|pve|boss>")
        end
        return true
    end

    if cmd == "/live" then
        if UI.ModPanelWnd and type(UI.ModPanelWnd.ApplyLiveBattleSettings) == "function" then
            UI.ModPanelWnd:ApplyLiveBattleSettings()
            self:Msg(chatObj, "Live bot/AI settings applied!")
        else
            self:Msg(chatObj, "Mod panel not loaded")
        end
        return true
    end

    if cmd == "/bots" then
        local n = tonumber(args[2])
        if n and n >= 0 and n <= 31 then
            _G.ModCfg.bots = math.floor(n)
            if UI.ModPanelWnd then
                local g = UI.ModPanelWnd:GetGroupCfg()
                if UI.ModPanelWnd:IsTeamOnlyGroup() then
                    g.teamBots = math.max(0, math.min(11, math.floor(n)))
                else
                    local ally = math.floor(n / 2)
                    g.allyBots = math.max(0, math.min(15, ally))
                    g.enemyBots = math.max(0, math.min(16, math.floor(n) - g.allyBots))
                end
                UI.ModPanelWnd:SetBots(0, "enemy")
            end
            self:Msg(chatObj, "Bots count set to: " .. _G.ModCfg.bots)
        else
            self:Msg(chatObj, "Usage: /bots <0..31>")
        end
        return true
    end

    if cmd == "/dmg" then
        local n = tonumber(args[2])
        if n and n > 0 and n <= 100 then
            _G.ModCfg.dmg = n
            if _G.ModCfg.ship then _G.ModCfg.ship.dmgMult = n end
            if UI.ModPanelWnd then UI.ModPanelWnd:ApplyShipStats() end
            self:Msg(chatObj, "Damage multiplier set to: x" .. tostring(n))
        else
            self:Msg(chatObj, "Usage: /dmg <0.1..100> (current: x" .. tostring(_G.ModCfg.dmg) .. ")")
        end
        return true
    end

    if cmd == "/resp" then
        local n = tonumber(args[2])
        if n and n >= 0 and n <= 10 then
            _G.ModCfg.resp = n
            self:Msg(chatObj, "Respawn multiplier set to: x" .. tostring(n))
        else
            self:Msg(chatObj, "Usage: /resp <0..10>")
        end
        return true
    end

    if cmd == "/ff" then
        _G.ModCfg.ff = (args[2] == "1" or args[2] == "true")
        self:Msg(chatObj, "FriendlyFire = " .. tostring(_G.ModCfg.ff))
        return true
    end

    if cmd == "/bal" then
        _G.ModCfg.bal = (args[2] == "1" or args[2] == "true")
        self:Msg(chatObj, "AutoBalance = " .. tostring(_G.ModCfg.bal))
        return true
    end

    if cmd == "/noresp" then
        _G.ModCfg.noresp = (args[2] == "1" or args[2] == "true")
        self:Msg(chatObj, "DisableInfiniteRespawn = " .. tostring(_G.ModCfg.noresp))
        return true
    end

    if cmd == "/ai" then
        if args[2] == "list" or not args[2] then
            self:Msg(chatObj, "AI presets: targets, t3, t5, nightmare, portal, bzs5, bzs4, bzs3, Hard, Harder")
            return true
        end
        local found = self:ResolveAi(args[2])
        if found then
            _G.ModCfg.ai = found
            if UI.ModPanelWnd then UI.ModPanelWnd:SetAi("enemy", found) end
            self:Msg(chatObj, "AI preset set to: " .. found)
        else
            self:Msg(chatObj, "AI preset not found: " .. tostring(args[2]))
        end
        return true
    end

    if cmd == "/maps" then
        local maps = self:GetPvpMaps()
        for idx, m in ipairs(maps) do
            if idx <= 25 then self:Msg(chatObj, string.format("%d) %s", idx, m)) end
        end
        return true
    end

    if cmd == "/buff" then
        local lvl = tonumber(args[2])
        if lvl == 1 or lvl == 2 then
            local rid = _G.MasterServer_UnlimPveUpgradePlayerLevel(lvl)
            self:Msg(chatObj, "PvE Buff " .. (lvl == 1 and "Attack" or "Defense") .. " upgrade sent (req=" .. tostring(rid) .. ")")
        else
            self:Msg(chatObj, "Usage: /buff 1 (Attack) or /buff 2 (Defense)")
        end
        return true
    end

    if cmd == "/god" then
        local en
        if args[2] == nil then
            en = not (_G.ModCfg.ship and _G.ModCfg.ship.godMode)
        else
            en = (args[2] == "1" or args[2] == "true" or args[2] == "on")
        end
        if UI.ModPanelWnd then
            local ok = pcall(function()
                UI.ModPanelWnd:ApplyGodMode(en)
            end)
            self:Msg(chatObj, "God Mode = " .. tostring(en) .. (ok and "" or " (ERR)"))
        else
            self:Msg(chatObj, "Mod panel not loaded")
        end
        return true
    end

    if cmd == "/ship" then
        local key = args[2] and string.lower(args[2]) or nil
        local s = _G.ModCfg and _G.ModCfg.ship
        if not s or not key then
            self:Msg(chatObj, "Usage: /ship <hull|shield|dmg|speed|energy|overdrive|reset> [mult]")
            return true
        end
        if key == "reset" then
            s.hullMult = 1; s.shieldMult = 1; s.dmgMult = 1; s.speedMult = 1; s.energyMult = 1; s.godMode = false
            if UI.ModPanelWnd then pcall(function() UI.ModPanelWnd:ResetShipStats() end) end
            self:Msg(chatObj, "Ship stats reset to 1.0x")
            return true
        end
        if key == "overdrive" or key == "god" then
            s.hullMult = 5.0; s.shieldMult = 5.0; s.dmgMult = 5.0; s.speedMult = 2.0; s.energyMult = 5.0
            if UI.ModPanelWnd then
                pcall(function()
                    UI.ModPanelWnd:ApplyGodMode(true)
                end)
            end
            self:Msg(chatObj, "Ship OVERDRIVE applied (God Mode ON, x5 stats, x2 speed)")
            return true
        end
        local mult = tonumber(args[3])
        if not mult or mult <= 0 or mult > 100 then
            self:Msg(chatObj, "Usage: /ship <hull|shield|dmg|speed|energy|overdrive|reset> <0.1..100>")
            return true
        end
        local ok = false
        if key == "hull" then s.hullMult = mult; ok = true
        elseif key == "shield" then s.shieldMult = mult; ok = true
        elseif key == "dmg" then s.dmgMult = mult; ok = true
        elseif key == "speed" then s.speedMult = mult; ok = true
        elseif key == "energy" then s.energyMult = mult; ok = true
        end
        if not ok then
            self:Msg(chatObj, "Unknown stat: " .. tostring(key) .. " (use hull/shield/dmg/speed/energy/overdrive/reset)")
            return true
        end
        if UI.ModPanelWnd then pcall(function() UI.ModPanelWnd:ApplyShipStats() end) end
        self:Msg(chatObj, "Ship " .. tostring(key) .. " = x" .. tostring(mult) .. " (applied)")
        return true
    end

    if cmd == "/allybots" then
        local n = tonumber(args[2])
        if n and UI.ModPanelWnd then
            if UI.ModPanelWnd:IsTeamOnlyGroup() then
                UI.ModPanelWnd:SetGroup("pvp")
            end
            local g = UI.ModPanelWnd:GetGroupCfg()
            g.allyBots = math.max(0, math.min(15, math.floor(n)))
            UI.ModPanelWnd:SetBots(0, "ally")
            self:Msg(chatObj, "Ally bots [" .. UI.ModPanelWnd:GetGroup() .. "] = " .. tostring(g.allyBots))
        else
            self:Msg(chatObj, "Usage: /allybots <0..15>")
        end
        return true
    end

    if cmd == "/enemybots" then
        local n = tonumber(args[2])
        if n and UI.ModPanelWnd then
            if UI.ModPanelWnd:IsTeamOnlyGroup() then
                UI.ModPanelWnd:SetGroup("pvp")
            end
            local g = UI.ModPanelWnd:GetGroupCfg()
            g.enemyBots = math.max(0, math.min(16, math.floor(n)))
            UI.ModPanelWnd:SetBots(0, "enemy")
            self:Msg(chatObj, "Enemy bots [" .. UI.ModPanelWnd:GetGroup() .. "] = " .. tostring(g.enemyBots))
        else
            self:Msg(chatObj, "Usage: /enemybots <0..16>")
        end
        return true
    end

    if cmd == "/teambots" then
        local n = tonumber(args[2])
        if n and UI.ModPanelWnd then
            if not UI.ModPanelWnd:IsTeamOnlyGroup() then
                UI.ModPanelWnd:SetGroup("pve")
            end
            local g = UI.ModPanelWnd:GetGroupCfg()
            g.teamBots = math.max(0, math.min(11, math.floor(n)))
            UI.ModPanelWnd:SetBots(0, "team")
            self:Msg(chatObj, "Team bots [" .. UI.ModPanelWnd:GetGroup() .. "] = " .. tostring(g.teamBots))
        else
            self:Msg(chatObj, "Usage: /teambots <0..11>")
        end
        return true
    end

    if cmd == "/allyai" then
        if args[2] == "list" or not args[2] then
            self:Msg(chatObj, "Usage: /allyai <targets|t3|t5|nightmare|portal|bzs5|list>")
            return true
        end
        local resolved = self:ResolveAi(args[2])
        if resolved and UI.ModPanelWnd and UI.ModPanelWnd:SetAi("ally", resolved) then
            self:Msg(chatObj, "Ally AI [" .. UI.ModPanelWnd:GetGroup() .. "] = " .. tostring(resolved))
        else
            self:Msg(chatObj, "Invalid AI preset: " .. tostring(args[2]))
        end
        return true
    end

    if cmd == "/enemyai" then
        if args[2] == "list" or not args[2] then
            self:Msg(chatObj, "Usage: /enemyai <targets|t3|t5|nightmare|portal|bzs5|list>")
            return true
        end
        local resolved = self:ResolveAi(args[2])
        if resolved and UI.ModPanelWnd and UI.ModPanelWnd:SetAi("enemy", resolved) then
            self:Msg(chatObj, "Enemy AI [" .. UI.ModPanelWnd:GetGroup() .. "] = " .. tostring(resolved))
        else
            self:Msg(chatObj, "Invalid AI preset: " .. tostring(args[2]))
        end
        return true
    end

    if cmd == "/teamai" then
        if args[2] == "list" or not args[2] then
            self:Msg(chatObj, "Usage: /teamai <targets|t3|t5|nightmare|portal|bzs5|list>")
            return true
        end
        local resolved = self:ResolveAi(args[2])
        if resolved and UI.ModPanelWnd and UI.ModPanelWnd:SetAi("team", resolved) then
            self:Msg(chatObj, "Team AI [" .. UI.ModPanelWnd:GetGroup() .. "] = " .. tostring(resolved))
        else
            self:Msg(chatObj, "Invalid AI preset: " .. tostring(args[2]))
        end
        return true
    end

    if cmd == "/boss" then
        local bl = UI.ModPanelWnd and UI.ModPanelWnd.bossList
        if args[2] == "list" or not args[2] then
            if type(bl) == "table" then
                for idx, b in ipairs(bl) do
                    self:Msg(chatObj, string.format("%d) %s [%s]", idx, tostring(b.label), tostring(b.mission)))
                end
            end
            return true
        end
        if type(bl) == "table" then
            local idxNum = tonumber(args[2])
            if idxNum and bl[idxNum] then
                _G.ModCfg.bossIdx = idxNum
                if UI.ModPanelWnd then UI.ModPanelWnd:Refresh() end
                self:Msg(chatObj, "Boss selected: " .. tostring(bl[idxNum].label))
                return true
            end
            local low = string.lower(args[2])
            for idx, b in ipairs(bl) do
                if string.find(string.lower(tostring(b.label)), low, 1, true)
                or string.find(string.lower(tostring(b.mission)), low, 1, true) then
                    _G.ModCfg.bossIdx = idx
                    if UI.ModPanelWnd then UI.ModPanelWnd:Refresh() end
                    self:Msg(chatObj, "Boss selected: " .. tostring(b.label))
                    return true
                end
            end
        end
        self:Msg(chatObj, "Boss not found: " .. tostring(args[2]))
        return true
    end

    if cmd == "/startboss" then
        if UI.ModPanelWnd then
            local bl = UI.ModPanelWnd.bossList or {}
            if args[2] then
                local idxNum = tonumber(args[2])
                if idxNum and bl[idxNum] then
                    _G.ModCfg.bossIdx = idxNum
                else
                    local low = string.lower(args[2])
                    for idx, b in ipairs(bl) do
                        if string.find(string.lower(tostring(b.label)), low, 1, true)
                        or string.find(string.lower(tostring(b.mission)), low, 1, true) then
                            _G.ModCfg.bossIdx = idx
                            break
                        end
                    end
                end
            end
            local bEntry = bl[_G.ModCfg.bossIdx or 1] or bl[1]
            local ok = pcall(function() UI.ModPanelWnd:LaunchBossMission(bEntry) end)
            self:Msg(chatObj, "Start Boss (" .. tostring(bEntry and bEntry.mission) .. ")" .. (ok and " sent" or " (ERR)"))
        else
            self:Msg(chatObj, "Mod panel not loaded")
        end
        return true
    end

    local function canLaunchFromChat()
        if UI.IsInBattle and UI:IsInBattle() then
            self:Msg(chatObj, "Leave battle first to launch modes.")
            return false
        end
        if UI.ModPanelWnd and type(UI.ModPanelWnd.CheckCanStartQueue) == "function" then
            local okQ, reason = UI.ModPanelWnd:CheckCanStartQueue()
            if not okQ then
                if reason == "not_squad_leader" then
                    self:Msg(chatObj, "Only squad leader can start matchmaking.")
                elseif reason == "already_in_queue" then
                    self:Msg(chatObj, "Already in matchmaking queue.")
                else
                    self:Msg(chatObj, "Leave battle first to launch modes.")
                end
                return false
            end
        end
        return true
    end

    if cmd == "/pvp" then
        if not canLaunchFromChat() then return true end
        if UI.ModPanelWnd then UI.ModPanelWnd:SetGroup("pvp"); UI.ModPanelWnd:SaveLiveConfig() end
        UI.GameplayWnd:PrepareAndStartArcade()
        self:Msg(chatObj, "Starting PvP Arcade...")
        return true
    end

    if cmd == "/coop" or cmd == "/train" then
        if not canLaunchFromChat() then return true end
        if UI.ModPanelWnd then
            UI.ModPanelWnd:SetGroup(cmd == "/coop" and "coop" or "practice")
            UI.ModPanelWnd:SaveLiveConfig()
        end
        local mm = (cmd == "/coop") and { coop_vs_ai = 1, region = UI:GetGameRegion() } or { practice = 1, region = UI:GetGameRegion() }
        UI.GameplayWnd:SetGameplay({ mmParams = mm })
        UI.GameplayWnd:StartMatchMaking()
        self:Msg(chatObj, "Starting " .. (cmd == "/coop" and "Coop vs AI" or "Practice") .. "...")
        return true
    end

    if cmd == "/brawl" then
        if not canLaunchFromChat() then return true end
        if UI.ModPanelWnd then UI.ModPanelWnd:SetGroup("brawl"); UI.ModPanelWnd:SaveLiveConfig() end
        local brList = UI.ModPanelWnd and UI.ModPanelWnd.brawls or { { key = "gtdm", label = "GTDM (x3 Damage)" } }
        if args[2] then
            local idxNum = tonumber(args[2])
            if idxNum and brList[idxNum] then
                _G.ModCfg.brawlIdx = idxNum
            else
                local low = string.lower(args[2])
                for idx, b in ipairs(brList) do
                    if string.find(string.lower(tostring(b.key)), low, 1, true)
                    or string.find(string.lower(tostring(b.label)), low, 1, true) then
                        _G.ModCfg.brawlIdx = idx
                        break
                    end
                end
            end
        end
        local br = brList[_G.ModCfg.brawlIdx or 1] or brList[1]
        local mm = { brawl = 1, region = UI:GetGameRegion() }
        mm[br.key] = 1
        UI.GameplayWnd:SetGameplay({ mmParams = mm })
        UI.GameplayWnd:StartMatchMaking()
        self:Msg(chatObj, "Starting Brawl (" .. tostring(br.key) .. ")...")
        return true
    end

    if cmd == "/ow" then
        if not canLaunchFromChat() then return true end
        if UI.ModPanelWnd then UI.ModPanelWnd:SaveLiveConfig() end
        UI.GameplayWnd:PrepareAndStartFreeSpace(1, -1)
        self:Msg(chatObj, "Undocking to Open Space...")
        return true
    end

    if cmd == "/pve" then
        if not canLaunchFromChat() then return true end
        local pveList = self:GetPveList()
        if args[2] == "list" then
            for idx, m in ipairs(pveList) do self:Msg(chatObj, string.format("%d) %s", idx, m)) end
            return true
        end
        local target = pveList[1] or "bigship_building_2_normal"
        if args[2] then
            local idx = tonumber(args[2])
            if idx and pveList[idx] then
                target = pveList[idx]
            else
                local low = string.lower(args[2])
                for _, m in ipairs(pveList) do
                    if string.find(string.lower(m), low, 1, true) then target = m; break end
                end
            end
        end
        _G.ModCfg.pveMission = target
        if UI.ModPanelWnd and type(UI.ModPanelWnd.LaunchPveMission) == "function" then
            UI.ModPanelWnd:LaunchPveMission(target)
        else
            UI.GameplayWnd:SetGameplay({ mmParams = { pve = 1, pve_mission = target, region = UI:GetGameRegion(), scheduled = false } })
            UI.GameplayWnd:StartMatchMaking()
        end
        self:Msg(chatObj, "Starting PvE: " .. tostring(target))
        return true
    end

    if cmd == "/custom" then
        if not canLaunchFromChat() then return true end
        if args[2] and tonumber(args[2]) then _G.ModCfg.bots = math.max(0, math.min(31, math.floor(tonumber(args[2])))) end
        if args[3] then
            local r = self:ResolveAi(args[3])
            if r then _G.ModCfg.ai = r end
        end
        if args[4] then
            local maps = self:GetPvpMaps()
            local idx = tonumber(args[4])
            if idx and maps[idx] then _G.ModCfg.map = maps[idx] else _G.ModCfg.map = args[4] end
        end
        if UI.ModPanelWnd and type(UI.ModPanelWnd.SaveLiveConfig) == "function" then
            UI.ModPanelWnd:SaveLiveConfig()
        end
        local settings = {
            name = "MOD Battle",
            levelName = _G.ModCfg.map,
            gameMode = _G.ModCfg.mode,
            regionPreference = 0,
            withPresetVessels = false,
            balancePlayers = _G.ModCfg.bal,
            password = nil,
            rankMask = 0,
            roleMask = 0,
            friendlyFire = _G.ModCfg.ff,
            selfDamage = true,
            botsCount = _G.ModCfg.bots,
            botPresetName = _G.ModCfg.ai,
            cyberSport = false,
            firstTeamClanShip = "",
            secondTeamClanShip = "",
            damageMultiplier = _G.ModCfg.dmg,
            respawnTimeMultiplier = _G.ModCfg.resp,
            disableInfiniteRespawn = _G.ModCfg.noresp,
        }
        local req = _G.MasterServer_LobbyCreate(settings)
        self:Msg(chatObj, string.format("LobbyCreate req=%s | Bots=%d | AI=%s | Dmg=x%.2f | Map=%s",
            tostring(req), _G.ModCfg.bots, tostring(_G.ModCfg.ai), _G.ModCfg.dmg, tostring(_G.ModCfg.map)))
        return true
    end

    return false
end

local _orig_Chat_HandleInput = UI.Chat.HandleInput
function UI.Chat:HandleInput( text )
    if type(text) == "string" and string.sub(text, 1, 1) == "/" then
        local ok, handled = pcall(function() return UI.Mod:HandleCommand(self, text) end)
        if not ok then
            self:AddSystemMessage("[MOD ERROR] " .. tostring(handled))
            return
        end
        if handled then return end
    end
    return _orig_Chat_HandleInput(self, text)
end