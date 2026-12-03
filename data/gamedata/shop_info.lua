--���� ����������� ����� �� ������� � ��������� ��������� ����� ������ ��������� � ����������
-- ������� ��������� � ��������:
--	units	�������� �� � �����
--	sec  	�����
--	MV   	������������ ��������
--	m   		����������, �����
--	percent	�������� - �������������� ���������.
--	ShPM		��������� � ������

-- ��������� � ��������: ���������� ���������� � ������
--	time 	����� ������ ������	( sec )
--	recharge 	����� ����������� ������ 	( sec )
--	plus 	��������������� �����-�� �������� �������� 
--	minus 	��������� ��������
--	plus_mul	�������������� ��������������
--	max_mul	���������� ���������
--	energy_cost	��������� ����� ��������� 	( MV )
--	energy_cost_mul	�������������� ����������������� 	( percent )
--	energyPerSecond	��������� � ������� 	( MV )
--	damage_thermal	����������� 	( units )
--	damage_kinetic	����������� 	( units )
--	damage_emp	����������� 	( units )
--	damage_mul	�������������� ����������� 	( percent )
--	radius	������ ������ ������	( m )
--	radius_mul	�������������� ������ ������ 	( percent )
--	projectile_speed_mul	�������������� �������� ������ ������ 	( percent )
--	fire_rate	���� �������� (ShPS)
--	resist_thermal	������ �� ����������� ����������� 	( units )
--	resist_kinetic	������ �� ������������ ����������� 	( units )
--	resist_emp	������ �� ��� ����������� 	( units )


--������ ��������
StoreInfo =
{
    categories =
    {
        {
            name = "WEAPONS",
            moduleType = ai.ModuleType.WEAPON,
            subCategories =
            {
                { name = "LASERS", },
                { name = "RAIL_GUNS", },
                { name = "PLASMA_GUNS", },
            },
            equipment = true,
        },
        {
            name = "WEAPON_MOD",
            moduleType = ai.ModuleType.WEAPON_MOD,
            subCategories =
            {
                { name = "LASER_MOD", },
                { name = "RAIL_MOD", },
                { name = "PLASMA_MOD", },
            },
            equipment = true,
            sellOnly = true,
        },
        {
            name = "SECONDRY_WEAPON",
            moduleType = ai.ModuleType.ROCKET,
            subCategories =
            {
                { name = "AIMED_MISSILES", },
                { name = "MISSILES", },
                { name = "OTHERS", },
            },
            equipment = true,
            sellOnly = true,
        },
        {
            name = "ACTIVE_MODULES",
            moduleType = ai.ModuleType.ACTIVE,
            subCategories =
            {
                { name = "ACTIVE_SURVIVAL", },
                { name = "ACTIVE_SCOUT", },
                { name = "ACTIVE_ECM", },
                { name = "ACTIVE_RECON", },
                { name = "ACTIVE_TACKLER", },
                { name = "ACTIVE_COMMANDER", },
                { name = "ACTIVE_ATTACK", },
                { name = "ACTIVE_ENGINEER", },
                { name = "ACTIVE_GUARD", },
                { name = "ACTIVE_SNIPER", },
                { name = "ACTIVE_OVERSEER", },
            },
            equipment = true,
        },
        {
            name = "SHIP_MOD",
            subCategories =
            {
                { name = "HULL_MOD", moduleType = ai.ModuleType.ARMOR_MOD },
                { name = "SHIELD_MOD", moduleType = ai.ModuleType.SHIELD_MOD },
                { name = "ENGINE_MOD", moduleType = ai.ModuleType.ENGINE_MOD },
                { name = "CAPACITOR_MOD", moduleType = ai.ModuleType.CAPACITOR_MOD },
                { name = "COMP_MOD", moduleType = ai.ModuleType.CPU_MOD },
            },
            equipment = true,
        },
        {
            name = "AUTOGEN",
            --equipment = true,
            sellOnly = true,
        },
        {
            name = "TOKEN",
            subCategories =
            {
                { name = "RARE" },
                { name = "EPIC" },
            },
            sellOnly = true,
        }, 
        {
            name = "CRAFT",
            subCategories =
            {
                { name = "RESOURCE_T0", sellOnly = true, },
                { name = "RESOURCE_T1", sellOnly = true, },
                { name = "RESOURCE_OLD", sellOnly = true, },
                { name = "SHIP_PARTS", sellOnly = true, },
            },
            sellOnly = true,
        },
    }
}


-- ��������������� ������, ������������ ��� ���������� �������
StoreInfo.categoryName2Idx = {}

function StoreInfo:MakeCategoryName2Idx()

    self.categoryName2Idx = {}

    for mainIdx, mainInfo in pairs( StoreInfo.categories ) do

        local mainIdxInfo = { idx = mainIdx, sub = {} }
        self.categoryName2Idx[ mainInfo.name ] = mainIdxInfo

        if mainInfo.subCategories then
            for subIdx, subInfo in pairs( mainInfo.subCategories ) do
                mainIdxInfo.sub[ subInfo.name ] = subIdx
            end
        end
    end
end



StoreInfo:MakeCategoryName2Idx()
