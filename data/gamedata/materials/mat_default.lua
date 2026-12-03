-- ------------------------------------------------------------------------------------------
-- �������� �������(����������) ���������� �����
-- ------------------------------------------------------------------------------------------
--[[
��� ����������/�������� ����� �������������� ��������� ���� material_list.mel
  	�� ������������ � Maya'����� ��������, ����� ��������� ����� ��������� ��������� �� �������
	
	������� ���������� ������� ���������� ������� ������������� ������� ���������� Default � Flesh.
	
�������� �����.
	phys - ���������� ��������� ��������� (friction, restitution, ...), ��������� ��. ���� sys_data\gamedata\physics\def_mat.lua
	wheels_effect - ������� �� ��� ����� ���������� (Insane2)
	effects_color - ���� �������� �� ��� ����� ���������� (Insane2)
	suspension_oscillation - ������������ ��������� �������� ���������� (Insane2)
	skidding_sound - ���� ����������/������ ���������� (������ ��� �����)
	tire_sound - ���� ������� ���������� (������ ��� �����)
	scratch_sound - ���� "���������" ����������/SpaceShip'� � �����������. �������� ������ ��� ������
	scratch_effect - ������ "���������" ����������/SpaceShip'� � �����������
	collision_sound	- ���� �������. ������������� ��� ����� �������� �������. ���������� ����� �� �����������, � ������������� ������
	vehicle_collision_sound - ����������� ���� ������� Vehicle/SpaceShip � ���� ����������. �������� ������ �� ����(� ������� �� collision_sound)
	
	������� �� ��������� - ������ �������� impact_type ����������� � ������. �������� railgun plasma. �������� - ������� � ���������
	impact_type = 
	{
		particle_effect	- ��� �������, �������������� � ����� ��������� (������������ ���� Y)
		sound 			- ��� �����, �������������� ��� ���������
		decal			- ����� ������������� �� ������ �� ������� ������
		decal_size		- ������ ������
		violence		- <bool> ������� ��� "��������" ��������. � ������ LowViolence ������� �� ��������
	}
	
]]

--
Materials.Default = 
{
	desc = 'Default game material, with default physics',
	phys = phys_mats.default,

	-- ����� ��������
	--collision_sound = "",
	--vehicle_collision_sound = "",
	--scratch_sound = "",
	scratch_effect = "particles/materials/metal_scratch2",
}

Materials.Default.railgun = { sound = "sound/hit/Railgun-Rock", }
Materials.Default.plasma = { sound = "sound/hit/Plasma-ShipMetalMk1", }
Materials.Default.plasma_cloud = { sound = "sound/hit/Plasma-ShipMetalMk1", }
Materials.Default.disintegrator = { sound = "sound/hit/disintegrator_hit", }
Materials.Default.rocket = { sound = "", }
Materials.Default.singularity = { sound = "", }
Materials.Default.laser = { sound = "", }
Materials.Default.lasersniper = { sound = "sound/hit/Plasma-ShipMetalMk1", }
Materials.Default.crystal_shard = { sound = "sound/hit/Railgun-Rock", }